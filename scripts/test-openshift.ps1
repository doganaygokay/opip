<#
.SYNOPSIS
    Tests the OpenShift manifests (deploy/openshift) on a throwaway Kubernetes in Docker (k3s).
.DESCRIPTION
    Builds the images, starts k3s in a container named opip-k3s, and applies overlays/local: the
    namespace enforces the restricted Pod Security profile and every pod runs with an arbitrary UID
    and group 0, as under OpenShift's restricted SCC. Then checks one container per pod, the UID,
    the API through the frontend, synthetic data, an import from the upload volume, a forecast,
    the network policies, and that data survives restarted pods.

    Never touches another cluster: every kubectl call uses the kubeconfig of opip-k3s, written to a
    temporary file. The normal stack and its data are not affected.
.PARAMETER Keep
    Leave k3s running afterwards (kubeconfig path is printed). Remove it with -Remove.
.PARAMETER Remove
    Only remove the k3s container.
#>
param([switch]$Keep, [switch]$Remove)
$ErrorActionPreference = 'Stop'
$k3sImage = 'rancher/k3s:v1.32.2-k3s1'
$container = 'opip-k3s'
$namespace = 'opip-test'
$port = 6445
$webPort = 18080
$kubeconfig = Join-Path $env:TEMP 'opip-k3s.yaml'
$script:failures = 0

function Invoke-Native([scriptblock]$Command) {
    # PowerShell 5.1 turns stderr of native programs into errors; only the exit code counts here.
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { $output = & $Command 2>&1 | ForEach-Object { "$_" } }
    finally { $ErrorActionPreference = $previous }
    return [pscustomobject]@{ Code = $LASTEXITCODE; Output = ($output -join "`n") }
}

function Invoke-Kube {
    $arguments = @('--kubeconfig', $kubeconfig, '-n', $namespace) + $args
    $result = Invoke-Native { kubectl @arguments }
    if ($result.Code -ne 0) { throw "kubectl $($args -join ' '): $($result.Output)" }
    return $result.Output
}

function Remove-K3s {
    Invoke-Native { docker rm -f -v $container } | Out-Null
    Remove-Item $kubeconfig -ErrorAction SilentlyContinue
}

function Test-Step([string]$Name, [scriptblock]$Check) {
    try {
        $result = & $Check
        if ($result -ne $true) { throw "unexpected result: $result" }
        Write-Host "PASS  $Name"
    }
    catch {
        Write-Host "FAIL  $Name ($($_.Exception.Message))"
        $script:failures++
    }
}

function Wait-Job([string]$JobId) {
    $deadline = (Get-Date).AddMinutes(5)
    do {
        Start-Sleep -Seconds 1
        $job = Invoke-RestMethod "$web/api/v1/jobs/$JobId"
        if ($job.status -eq 'completed') { return $job }
        if ($job.status -in 'failed', 'cancelled') { throw "job $($job.status): $($job.error)" }
    } while ((Get-Date) -lt $deadline)
    throw 'the job did not finish within 5 minutes'
}

function Get-Pod([string]$Name) {
    return Invoke-Kube get pod -l "app.kubernetes.io/name=$Name" --field-selector=status.phase=Running -o 'jsonpath={.items[0].metadata.name}'
}

function Test-Reach([string]$FromPod, [string]$Target, [int]$TargetPort) {
    $code = "import socket; socket.create_connection(('$Target', $TargetPort), 3)"
    return (Invoke-Native { kubectl --kubeconfig $kubeconfig -n $namespace exec $FromPod -- python -c $code }).Code -eq 0
}

function Start-PortForward {
    $process = Start-Process kubectl -PassThru -WindowStyle Hidden -ArgumentList @(
        '--kubeconfig', $kubeconfig, '-n', $namespace, 'port-forward', 'service/opip-frontend', "${webPort}:8080")
    $deadline = (Get-Date).AddSeconds(30)
    do {
        Start-Sleep -Seconds 1
        try { Invoke-RestMethod "$web/healthz" | Out-Null; return $process } catch { }
    } while ((Get-Date) -lt $deadline)
    throw 'port forwarding did not start'
}

function Wait-Rollout {
    Invoke-Kube rollout status statefulset/opip-postgres --timeout=300s | Out-Null
    foreach ($name in 'opip-backend', 'opip-worker', 'opip-analysis-worker', 'opip-frontend') {
        Invoke-Kube rollout status "deployment/$name" --timeout=300s | Out-Null
    }
}

if ($Remove) { Remove-K3s; Write-Host 'k3s removed.'; exit 0 }

$web = "http://127.0.0.1:$webPort"
$forward = $null
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    Write-Host '== Images =='
    $build = Invoke-Native { docker compose build backend frontend }
    if ($build.Code -ne 0) { throw "docker compose build failed:`n$($build.Output)" }
    $tar = Join-Path $env:TEMP 'opip-k3s-images.tar'
    $save = Invoke-Native { docker save -o $tar opip-backend:local opip-frontend:local postgres:17.12-alpine3.25 }
    if ($save.Code -ne 0) { throw "docker save failed: $($save.Output)" }

    Write-Host '== k3s =='
    Remove-K3s
    $run = Invoke-Native {
        docker run -d --name $container --privileged -p "127.0.0.1:${port}:6443" $k3sImage server `
            --disable=traefik --disable=metrics-server --tls-san=127.0.0.1
    }
    if ($run.Code -ne 0) { throw "k3s did not start: $($run.Output)" }
    $deadline = (Get-Date).AddMinutes(3)
    do {
        Start-Sleep -Seconds 2
        $config = Invoke-Native { docker exec $container cat /etc/rancher/k3s/k3s.yaml }
    } while ($config.Code -ne 0 -and (Get-Date) -lt $deadline)
    if ($config.Code -ne 0) { throw 'k3s wrote no kubeconfig' }
    $config.Output.Replace('https://127.0.0.1:6443', "https://127.0.0.1:$port") |
        Set-Content -Path $kubeconfig -Encoding ascii
    # Guard: this kubeconfig must point at the local container and nowhere else.
    if (-not (Select-String -Path $kubeconfig -SimpleMatch "server: https://127.0.0.1:$port" -Quiet)) {
        throw 'kubeconfig does not point at the local k3s'
    }
    do {
        Start-Sleep -Seconds 2
        $nodes = Invoke-Native { kubectl --kubeconfig $kubeconfig get nodes }
    } while ($nodes.Output -notmatch ' Ready ' -and (Get-Date) -lt $deadline)
    Invoke-Native { docker cp $tar "${container}:/images.tar" } | Out-Null
    $import = Invoke-Native { docker exec $container ctr -n k8s.io images import /images.tar }
    Remove-Item $tar
    if ($import.Code -ne 0) { throw "image import failed: $($import.Output)" }

    Write-Host '== Deploy =='
    $applied = Invoke-Native { kubectl --kubeconfig $kubeconfig apply -f deploy/openshift/overlays/local/namespace.yaml }
    if ($applied.Code -ne 0) { throw $applied.Output }
    $password = [Convert]::ToBase64String((1..24 | ForEach-Object { [byte](Get-Random -Maximum 256) }))
    Invoke-Kube create secret generic opip-db "--from-literal=password=$password" | Out-Null
    $applied = Invoke-Native { kubectl --kubeconfig $kubeconfig apply -k deploy/openshift/overlays/local }
    if ($applied.Code -ne 0 -or $applied.Output -match 'violate PodSecurity') { throw $applied.Output }
    Invoke-Kube wait --for=condition=complete job/opip-migrate --timeout=300s | Out-Null
    Wait-Rollout
    $forward = Start-PortForward

    Write-Host '== Checks =='
    Test-Step 'Every pod has exactly one container' {
        $pods = (Invoke-Kube get pods -o json | ConvertFrom-Json).items
        $wrong = $pods | Where-Object { $_.spec.containers.Count -ne 1 -or $_.spec.initContainers }
        $pods.Count -ge 6 -and -not $wrong
    }
    Test-Step 'Pods run with the assigned UID, group 0, no root' {
        $ids = foreach ($name in 'opip-postgres', 'opip-backend', 'opip-worker', 'opip-analysis-worker', 'opip-frontend') {
            $pod = Get-Pod $name
            # Two calls: PowerShell 5.1 breaks quoted arguments of native programs. '--' is quoted,
            # otherwise PowerShell drops it before it reaches kubectl.
            '{0}:{1}' -f (Invoke-Kube exec $pod '--' id -u).Trim(), (Invoke-Kube exec $pod '--' id -g).Trim()
        }
        @($ids | Where-Object { $_ -eq '1000690000:0' }).Count -eq 5
    }
    Test-Step 'Frontend serves the interface and proxies the API' {
        (Invoke-WebRequest $web -UseBasicParsing).Content.Contains('<div id="root">') -and
        (Invoke-RestMethod "$web/api/v1/ready").status -eq 'ready'
    }
    Test-Step 'Synthetic data is generated and imported (data worker writes its volume)' {
        $body = @{
            name = 'OpenShift test'; days = 24; resolution_minutes = 60; deployments = 2
            clusters = @(@{ cluster_id = 'k8s-synthetic' })
        } | ConvertTo-Json -Depth 4
        $script:run = Invoke-RestMethod "$web/api/v1/synthetic/generate" -Method Post -Body $body -ContentType 'application/json'
        $result = (Wait-Job $script:run.job.id).result
        $result.records_written -gt 1000 -and $result.records_imported -eq $result.records_written
    }
    Test-Step 'A forecast runs on the analysis worker' {
        $body = @{ cluster_id = 'k8s-synthetic'; model = 'linear'; horizon_days = 7 } | ConvertTo-Json
        $job = Invoke-RestMethod "$web/api/v1/forecasts" -Method Post -Body $body -ContentType 'application/json'
        $forecast = Invoke-RestMethod "$web/api/v1/forecasts/$((Wait-Job $job.id).result.forecast_id)"
        $forecast.series.Count -gt 0
    }
    Test-Step 'Files copied through opip-upload are imported' {
        Invoke-Kube scale deployment/opip-upload --replicas=1 | Out-Null
        Invoke-Kube rollout status deployment/opip-upload --timeout=120s | Out-Null
        $upload = Get-Pod 'opip-upload'
        Invoke-Kube cp backend/tests/data/awx-sample/nonprod-01 "${upload}:/data/incoming/nonprod-01" | Out-Null
        Invoke-Kube scale deployment/opip-upload --replicas=0 | Out-Null
        $body = @{
            cluster_id = 'nonprod-01'; display_name = 'NONPROD 01'; environment = 'NONPROD'
            source_type = 'local_folder'; folder_path = '/data/incoming/nonprod-01'
        } | ConvertTo-Json
        Invoke-RestMethod "$web/api/v1/clusters" -Method Post -Body $body -ContentType 'application/json' | Out-Null
        $body = @{ cluster_id = 'nonprod-01' } | ConvertTo-Json
        $job = Invoke-RestMethod "$web/api/v1/imports" -Method Post -Body $body -ContentType 'application/json'
        $result = (Wait-Job $job.id).result
        $result.batches_imported -eq 4 -and $result.batches_rejected -eq 0
    }
    Test-Step 'The backend and the data worker cannot write the import folder' {
        $code = "open('/data/incoming/x', 'w')"
        (Invoke-Native { kubectl --kubeconfig $kubeconfig -n $namespace exec (Get-Pod 'opip-worker') -- python -c $code }).Code -ne 0 -and
        (Invoke-Native { kubectl --kubeconfig $kubeconfig -n $namespace exec (Get-Pod 'opip-backend') -- python -c $code }).Code -ne 0
    }
    Test-Step 'Network policies: only the application reaches the database and the API' {
        $worker = Get-Pod 'opip-worker'
        Invoke-Kube scale deployment/opip-upload --replicas=1 | Out-Null
        Invoke-Kube rollout status deployment/opip-upload --timeout=120s | Out-Null
        $other = Get-Pod 'opip-upload'
        $allowed = (Test-Reach $worker 'opip-postgres' 5432)
        $blocked = -not (Test-Reach $other 'opip-postgres' 5432) -and
            -not (Test-Reach $other 'opip-backend' 8000) -and
            -not (Test-Reach $worker 'opip-backend' 8000)
        Invoke-Kube scale deployment/opip-upload --replicas=0 | Out-Null
        $proxied = (Invoke-RestMethod "$web/api/v1/ready").status -eq 'ready'
        $allowed -and $blocked -and $proxied
    }
    $script:peaks = foreach ($name in 'opip-postgres', 'opip-backend', 'opip-worker', 'opip-analysis-worker', 'opip-frontend') {
        $peak = Invoke-Native { kubectl --kubeconfig $kubeconfig -n $namespace exec (Get-Pod $name) -- cat /sys/fs/cgroup/memory.peak }
        # kubectl may print warnings into the same output; the value is the line with digits only.
        $bytes = $peak.Output -split "`n" | Where-Object { $_ -match '^\s*\d+\s*$' } | Select-Object -Last 1
        $text = if ($peak.Code -eq 0 -and $bytes) { '{0:N0} MiB' -f ([double]$bytes / 1MB) } else { 'not available' }
        '{0,-22} {1}' -f $name, $text
    }
    Test-Step 'Data survives restarted pods' {
        $before = (Invoke-RestMethod "$web/api/v1/metrics/summary?cluster_id=nonprod-01") | ConvertTo-Json -Depth 6 -Compress
        Invoke-Kube delete pod -l 'app.kubernetes.io/part-of=opip' --wait=true | Out-Null
        Wait-Rollout
        $script:forward.Kill()
        $script:forward = Start-PortForward
        $after = (Invoke-RestMethod "$web/api/v1/metrics/summary?cluster_id=nonprod-01") | ConvertTo-Json -Depth 6 -Compress
        $before.Length -gt 100 -and $before -eq $after
    }

    Write-Host '== Highest memory use per pod during the test (cgroup memory.peak) =='
    $script:peaks | ForEach-Object { Write-Host $_ }
}
catch {
    Write-Host "ERROR $($_.Exception.Message)"
    $script:failures++
    if (Test-Path $kubeconfig) {
        Invoke-Native { kubectl --kubeconfig $kubeconfig -n $namespace get pods } | ForEach-Object { Write-Host $_.Output }
    }
}
finally {
    if ($forward -and -not $forward.HasExited) { $forward.Kill() }
    Pop-Location
    if ($Keep) { Write-Host "k3s keeps running. kubectl --kubeconfig $kubeconfig -n $namespace get pods" }
    else { Remove-K3s }
}

if ($script:failures -gt 0) {
    Write-Host "$($script:failures) check(s) failed."
    exit 1
}
Write-Host 'All checks passed.'
