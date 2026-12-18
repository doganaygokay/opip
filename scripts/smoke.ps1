<#
.SYNOPSIS
    Checks the running stack end to end, including persistence.
    RESTARTS the stack: containers are removed and recreated, the data volume is kept.
    Generates a small synthetic dataset for a temporary cluster and deletes both again.
    Jobs that are running are interrupted and continue afterwards.
#>
$ErrorActionPreference = 'Stop'
$script:failures = 0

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

function Invoke-Sql([string]$Sql) {
    $output = docker compose exec -T postgres sh -c "psql -v ON_ERROR_STOP=1 -qtA -U `$POSTGRES_USER -d `$POSTGRES_DB -c \`"$Sql\`""
    if ($LASTEXITCODE -ne 0) { throw 'psql failed' }
    return $output
}

function Get-HostUrl([string]$Service, [int]$Port) {
    $address = docker compose port $Service $Port
    if ($LASTEXITCODE -ne 0 -or -not $address) { throw "$Service is not running; start the stack first" }
    return "http://$address"
}

function Wait-Job([string]$JobId) {
    $deadline = (Get-Date).AddMinutes(5)
    do {
        Start-Sleep -Seconds 1
        $job = Invoke-RestMethod "$web/api/v1/jobs/$JobId"
        if ($job.status -eq 'completed') { return $job }
        if ($job.status -in 'failed', 'cancelled') { throw "job $($job.status): $($job.error)" }
    } while ((Get-Date) -lt $deadline)
    throw 'the job did not finish within 5 minutes; the worker may be busy with another job'
}

function Get-Latest {
    $summary = Invoke-RestMethod "$web/api/v1/metrics/summary?cluster_id=$id"
    return $summary | ForEach-Object { $_.values | ConvertTo-Json -Compress }
}

Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    $web = Get-HostUrl 'frontend' 8080
    $api = Get-HostUrl 'backend' 8000
    $id = 'smoke-' + [guid]::NewGuid().ToString('N').Substring(0, 8)

    Test-Step 'Ports are bound to localhost only' {
        $published = docker compose ps --format '{{.Ports}}'
        -not ($published -match '0\.0\.0\.0:|\[::\]:')
    }
    Test-Step 'Backend health' { (Invoke-RestMethod "$api/api/v1/health").status -eq 'ok' }
    Test-Step 'Database reachable and migrations current' {
        (Invoke-RestMethod "$api/api/v1/ready").status -eq 'ready'
    }
    Test-Step 'OpenAPI documentation' {
        (Invoke-WebRequest "$api/docs" -UseBasicParsing).StatusCode -eq 200
    }
    Test-Step 'Frontend serves the application' {
        (Invoke-WebRequest $web -UseBasicParsing).Content.Contains('<div id="root">')
    }
    Test-Step 'Frontend deep link' {
        (Invoke-WebRequest "$web/settings/clusters" -UseBasicParsing).StatusCode -eq 200
    }
    Test-Step 'Frontend proxies the API' { (Invoke-RestMethod "$web/api/v1/ready").status -eq 'ready' }

    Test-Step 'Requests from other sites are refused' {
        try {
            Invoke-RestMethod "$web/api/v1/imports" -Method Post -Headers @{ 'Sec-Fetch-Site' = 'cross-site' } | Out-Null
            $false
        }
        catch { [int]$_.Exception.Response.StatusCode -eq 403 }
    }

    Test-Step 'Synthetic data is generated and imported' {
        $body = @{
            name = "Smoke test $id"; days = 24; resolution_minutes = 60; deployments = 2
            clusters = @(@{ cluster_id = $id })
        } | ConvertTo-Json -Depth 4
        $script:run = Invoke-RestMethod "$web/api/v1/synthetic/generate" -Method Post -Body $body -ContentType 'application/json'
        $result = (Wait-Job $script:run.job.id).result
        $result.records_written -gt 1000 -and $result.records_imported -eq $result.records_written
    }
    Test-Step 'History and CSV export equal the database' {
        $selection = "cluster_id=$id&metric=cluster_cpu_request"
        $series = (Invoke-RestMethod "$web/api/v1/metrics/history?$selection").series[0]
        $csv = (Invoke-WebRequest "$web/api/v1/metrics/export?$selection" -UseBasicParsing).Content
        $exported = @($csv | ConvertFrom-Csv).Count
        $row = Invoke-Sql ("SELECT count(*), round(avg(m.value)::numeric, 6) FROM cluster_metrics m" +
            " JOIN metric_series s ON s.id = m.series_id JOIN clusters c ON c.id = s.cluster_id" +
            " WHERE c.cluster_id = '$id' AND s.dataset_id = c.active_dataset_id" +
            " AND s.metric_name = 'cluster_cpu_request'")
        $count, $average = $row.Split('|')
        $exported -gt 300 -and $exported -eq [int]$count -and
        [math]::Abs($series.statistics.average - [double]::Parse($average, [cultureinfo]::InvariantCulture)) -lt 0.00001
    }
    Test-Step 'Event is registered and used by a forecast' {
        $start = (Get-Date).ToUniversalTime().AddDays(3).ToString('yyyy-MM-ddTHH:00:00Z')
        $body = @{
            cluster_id = $id; name = 'Smoke event'; kind = 'step'; starts_at = $start
            impacts = @{ cluster_cpu_request = 1000 }
        } | ConvertTo-Json
        $script:event = Invoke-RestMethod "$web/api/v1/events" -Method Post -Body $body -ContentType 'application/json'
        $body = @{ cluster_id = $id; model = 'linear'; horizon_days = 7 } | ConvertTo-Json
        $job = Invoke-RestMethod "$web/api/v1/forecasts" -Method Post -Body $body -ContentType 'application/json'
        $forecast = Invoke-RestMethod "$web/api/v1/forecasts/$((Wait-Job $job.id).result.forecast_id)"
        $cpu = $forecast.series | Where-Object metric_name -eq 'cluster_cpu_request'
        $cpu.effects[0].amount -eq 1000 -and $cpu.peak -gt $cpu.without_events.peak + 900
    }
    Test-Step 'Models are tested on later measurements' {
        $body = @{ cluster_id = $id } | ConvertTo-Json
        $job = Invoke-RestMethod "$web/api/v1/models/performance" -Method Post -Body $body -ContentType 'application/json'
        $test = (Wait-Job $job.id).result.backtest_id
        $scores = Invoke-RestMethod "$web/api/v1/models/performance/$test/scores?metric=cluster_cpu_request&horizon_days=1"
        $scores.models.Count -gt 4 -and $scores.models[0].windows -gt 0
    }
    Test-Step 'Forecast is calculated and stored' {
        $body = @{ cluster_id = $id; model = 'linear'; horizon_days = 7 } | ConvertTo-Json
        $job = Invoke-RestMethod "$web/api/v1/forecasts" -Method Post -Body $body -ContentType 'application/json'
        $script:forecast = (Wait-Job $job.id).result.forecast_id
        $points = Invoke-Sql ("SELECT count(*) FROM forecast_points p JOIN forecast_series s ON s.id = p.series_id" +
            " WHERE s.forecast_id = '$($script:forecast)' AND s.metric_name = 'cluster_cpu_request'")
        $points -eq '168'
    }
    Test-Step 'Recommendations add up and are only exported' {
        $body = @{ cluster_id = $id; days = 14 } | ConvertTo-Json
        $job = Invoke-RestMethod "$web/api/v1/optimization/runs" -Method Post -Body $body -ContentType 'application/json'
        Wait-Job $job.id | Out-Null
        $summary = Invoke-RestMethod "$web/api/v1/optimization/summary?cluster_id=$id"
        $csv = (Invoke-WebRequest "$web/api/v1/optimization/export.csv?cluster_id=$id" -UseBasicParsing).Content | ConvertFrom-Csv
        $gain = 0.0
        foreach ($row in @($csv)) { $gain += [double]::Parse($row.cpu_gain_all_replicas_cores, [cultureinfo]::InvariantCulture) }
        $yaml = Invoke-WebRequest "$web/api/v1/optimization/export.yaml?cluster_id=$id" -UseBasicParsing
        $text = [Text.Encoding]::UTF8.GetString($yaml.RawContentStream.ToArray())
        $summary.containers -gt 0 -and @($csv).Count -eq $summary.containers -and
        [math]::Abs($gain - ($summary.cpu.request - $summary.cpu.recommended)) -lt 0.000001 -and
        $text.StartsWith('# Suggested by OPIP and not applied.')
    }
    Test-Step 'Data survives container recreation' {
        $before = Get-Latest
        docker compose down | Out-Host
        docker compose up -d --wait | Out-Host
        if ($LASTEXITCODE -ne 0) { throw 'stack did not become healthy again' }
        $before -match 'cluster_cpu_request' -and $before -eq (Get-Latest) -and
        (Invoke-RestMethod "$web/api/v1/forecasts/$($script:forecast)").series.Count -eq 5
    }
    Test-Step 'Temporary dataset and cluster removed' {
        $uid = $script:run.dataset_uid
        Invoke-RestMethod "$web/api/v1/events/$($script:event.id)" -Method Delete | Out-Null
        $job = Invoke-RestMethod "$web/api/v1/synthetic/datasets/$uid" -Method Delete
        Wait-Job $job.id | Out-Null
        Invoke-Sql "DELETE FROM clusters WHERE cluster_id = '$id' AND active_dataset_id IS NULL" | Out-Null
        (Invoke-Sql "SELECT count(*) FROM clusters WHERE cluster_id = '$id'") -eq '0' -and
        -not (Test-Path "data/synthetic/$uid")
    }
}
finally {
    Pop-Location
}

if ($script:failures -gt 0) {
    Write-Host "$($script:failures) check(s) failed."
    exit 1
}
Write-Host 'All checks passed.'
