<#
.SYNOPSIS
    Measures OPIP under load, in a separate stack with its own database, ports and folders.
    The normal stack keeps running and is not touched, but the computer is busy meanwhile.
.DESCRIPTION
    1. Starts the stack of compose.load.yaml (http://localhost:13000).
    2. Generates and imports synthetic datasets. While they are generated, several simulated users
       read all pages.
    3. Reads all pages again without other work.
    The full test creates about 30 million measurements, takes about an hour and needs 5 GB of disk.
    -Quick takes a few minutes.
.PARAMETER Users
    Number of simultaneous users.
.PARAMETER Quick
    Generates the two smallest datasets only.
.PARAMETER Remove
    Deletes the load stack with its data and does nothing else.
#>
param(
    [ValidateRange(1, 100)][int]$Users = 10,
    [switch]$Quick,
    [switch]$Remove
)
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    $compose = '-p', 'opip-load', '-f', 'compose.yaml', '-f', 'compose.load.yaml'
    if ($Remove) {
        docker compose @compose down --volumes
        foreach ($name in 'synthetic', 'ground_truth', 'incoming') {
            if (Test-Path "data\load\$name") { Remove-Item -Recurse -Force "data\load\$name" }
        }
        Write-Host 'The load stack and its data are deleted.'
        exit 0
    }
    foreach ($name in 'synthetic', 'ground_truth', 'incoming') {
        New-Item -ItemType Directory -Force "data\load\$name" | Out-Null
    }
    docker compose @compose up -d --build --wait
    if ($LASTEXITCODE -ne 0) { throw 'the load stack did not start' }
    docker build --quiet --target test --tag opip-load-tests ./backend | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'the image with the load test was not built' }

    $run = 'run', '--rm', '--network', 'opip-load_web', 'opip-load-tests', 'python', '-m', 'tests.load.run'
    Write-Host '== A first dataset, so that there are pages to read =='
    docker @run generate --datasets short
    if ($LASTEXITCODE -ne 0) { throw 'the dataset was not generated' }

    # @() keeps a single name an array; splatting a string would pass its letters.
    $datasets = @(if ($Quick) { 'broken' } else { 'broken', 'fleet', 'year', 'large' })
    $generator = docker run -d --network opip-load_web opip-load-tests python -m tests.load.run generate --datasets @datasets
    Write-Host "== $Users users while data is generated =="
    docker @run browse --users $Users --seconds 60
    $busy = $LASTEXITCODE
    Write-Host '== Waiting for the datasets =='
    $generated = [int](docker wait $generator)
    docker logs $generator
    docker rm $generator | Out-Null
    Write-Host "== $Users users without other work =="
    docker @run browse --users $Users --seconds 60
    $idle = $LASTEXITCODE

    Write-Host '== Size of the database =='
    # Through standard input: Windows PowerShell drops quotes in arguments.
    $query = "ANALYZE; SELECT relname, n_live_tup AS measurements, pg_size_pretty(pg_total_relation_size(relid)) AS size FROM pg_stat_user_tables WHERE relname LIKE '%_metrics' ORDER BY relname;"
    $query | docker compose @compose exec -T postgres sh -c 'psql -q -U $POSTGRES_USER -d $POSTGRES_DB'
    Write-Host 'The stack keeps running at http://localhost:13000. Delete it with: scripts\load-test.ps1 -Remove'
    if ($busy -or $generated -or $idle) { Write-Host 'FAILED: see the errors above.'; exit 1 }
}
finally {
    Pop-Location
}
