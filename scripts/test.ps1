<#
.SYNOPSIS
    Runs every lint, type check and automated test in containers. The collector test against a
    local Prometheus is separate: scripts\test-collector.ps1.
    Uses a disposable database; the running OPIP stack and its data are not touched.
#>
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    Write-Host '== Backend =='
    docker compose -f compose.test.yaml run --build --rm backend-tests
    $backend = $LASTEXITCODE
    docker compose -f compose.test.yaml down --volumes

    Write-Host '== Collector (AWX playbook) =='
    docker build --quiet -f ansible/tests/Dockerfile -t opip-collector-tests ansible | Out-Null
    $collector = $LASTEXITCODE
    if ($collector -eq 0) {
        docker run --rm opip-collector-tests
        $collector = $LASTEXITCODE
    }

    Write-Host '== Frontend =='
    docker build --target test --tag opip-frontend-tests ./frontend
    $frontend = $LASTEXITCODE
    if ($frontend -eq 0) {
        docker run --rm opip-frontend-tests
        $frontend = $LASTEXITCODE
    }
}
finally {
    Pop-Location
}

if ($backend -ne 0 -or $frontend -ne 0 -or $collector -ne 0) {
    Write-Host "FAILED (exit codes: backend $backend, collector $collector, frontend $frontend)"
    exit 1
}
Write-Host 'All tests passed.'
