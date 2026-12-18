<#
.SYNOPSIS
    Tests the AWX collection without any real cluster: unit tests, then the playbook against a local
    Prometheus that holds the metrics of a small made-up OpenShift cluster, then OPIP's importer on
    what the playbook published, compared with values calculated by hand.
.PARAMETER Update
    Also replaces the sample in backend/tests/data/awx-sample, which scripts\test.ps1 imports.
#>
param([switch]$Update)
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
$prometheus = 'prom/prometheus:v3.8.1@sha256:2b6f734e372c1b4717008f7d0a0152316aedd4d13ae17ef1e3268dbfaf68041b'
$net, $volume, $name = 'opip-collector-test', 'opip-collector-test', 'opip-collector-prometheus'
$out = Join-Path ([IO.Path]::GetTempPath()) "opip-collector-$PID"
function Invoke-Docker { docker @args; if ($LASTEXITCODE -ne 0) { throw "docker $($args[0]) failed" } }
# Windows PowerShell turns any output on stderr into an error when errors stop the script.
function Invoke-Quiet { $ErrorActionPreference = 'Continue'; docker @args *> $null }
try {
    Write-Host '== Collector unit tests =='
    Invoke-Docker build --quiet -f ansible/tests/Dockerfile -t opip-collector-tests ansible | Out-Null
    Invoke-Docker run --rm opip-collector-tests

    Write-Host '== Prometheus with a made-up cluster =='
    Invoke-Docker network create $net | Out-Null
    Invoke-Docker volume create $volume | Out-Null
    New-Item -ItemType Directory -Force $out | Out-Null
    Invoke-Docker run --rm --user 0 -v "${volume}:/work" opip-collector-tests python tests/fixture.py /work
    Invoke-Docker run --rm --user 0 -v "${volume}:/work" --entrypoint promtool $prometheus tsdb create-blocks-from openmetrics /work/cluster.om /work/tsdb | Out-Null
    Invoke-Docker run -d --name $name --network $net --network-alias prometheus --network-alias prometheus-02 --user 0 -v "${volume}:/work" $prometheus `
        --config.file=/etc/prometheus/prometheus.yml --storage.tsdb.path=/work/tsdb --storage.tsdb.retention.time=100y | Out-Null

    Write-Host '== Playbook =='
    Invoke-Docker run --rm --network $net -v "${volume}:/work:ro" -v "${out}:/out" opip-collector-tests python tests/e2e.py

    Write-Host '== OPIP imports what the playbook published =='
    $ErrorActionPreference = 'Continue'
    docker compose -f compose.test.yaml run --build --quiet-build --rm -v "${out}:/sample:ro" -e OPIP_AWX_SAMPLE=/sample backend-tests `
        pytest -q -p no:cacheprovider tests/integration/test_awx_sample.py
    $imported = $LASTEXITCODE
    Invoke-Quiet compose -f compose.test.yaml down --volumes
    $ErrorActionPreference = 'Stop'
    if ($imported -ne 0) { throw 'the published files did not import as expected' }

    if ($Update) {
        $sample = 'backend/tests/data/awx-sample'
        if (Test-Path $sample) { Remove-Item -Recurse -Force $sample }
        Copy-Item -Recurse $out $sample
        Write-Host "Sample replaced: $sample"
    }
    Write-Host 'Collector tests passed.'
}
finally {
    Invoke-Quiet rm -f $name
    Invoke-Quiet network rm $net
    Invoke-Quiet volume rm $volume
    if (Test-Path $out) { Remove-Item -Recurse -Force $out }
    Pop-Location
}
