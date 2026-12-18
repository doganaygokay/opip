<#
.SYNOPSIS
    Goes back to a backup. Nothing is deleted: the present database is renamed and kept.
.DESCRIPTION
    The file is restored into a new database while OPIP keeps running. Only then OPIP is stopped, the
    two databases change places, and OPIP starts again. An older backup is migrated during the start.
    If the start fails, the databases change back.
.PARAMETER File
    A file written by backup.ps1.
.PARAMETER Yes
    Does not ask for confirmation.
.PARAMETER Load
    Uses the load test stack instead.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\restore.ps1 backups\opip-20261217-200000.dump
#>
param(
    [Parameter(Mandatory)][string]$File,
    [switch]$Yes,
    [switch]$Load
)
$ErrorActionPreference = 'Stop'
$path = (Resolve-Path $File).Path
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    . "$PSScriptRoot\database.ps1"
    $stamp = [DateTime]::UtcNow.ToString('yyyyMMddHHmmss')
    $new, $old = "${database}_new_$stamp", "${database}_before_$stamp"

    function Invoke-Sql([string]$Sql, [string]$In = 'postgres') {
        Invoke-Compose "exec -T postgres psql -U $user -d $In -v ON_ERROR_STOP=1 -Atc `"$Sql`""
    }
    function Switch-Database([string]$Away, [string]$In) {
        Invoke-Compose 'stop frontend backend worker analysis-worker'
        # Other programs, such as a database client, would prevent the change.
        Invoke-Sql "SELECT count(pg_terminate_backend(pid)) FROM pg_stat_activity WHERE datname IN ('$database', '$In')" | Out-Null
        Invoke-Sql "ALTER DATABASE $database RENAME TO $Away" | Out-Null
        Invoke-Sql "ALTER DATABASE $In RENAME TO $database" | Out-Null
    }

    if (-not $Yes) {
        Write-Host "OPIP will show the data of $path."
        Write-Host "The present database is kept as $old. OPIP is unavailable for about a minute."
        if ((Read-Host 'Type yes to continue') -ne 'yes') { Write-Host 'Nothing was changed.'; exit 1 }
    }

    $watch = [Diagnostics.Stopwatch]::StartNew()
    Write-Host 'Restoring into a new database ...'
    Invoke-Sql "CREATE DATABASE $new TEMPLATE template0" | Out-Null
    try {
        Invoke-Compose "exec -T postgres pg_restore -U $user -d $new --no-owner --exit-on-error --single-transaction < `"$path`""
        $revision = Invoke-Sql 'SELECT version_num FROM alembic_version' $new
        $clusters = Invoke-Sql 'SELECT count(*) FROM clusters' $new
        Invoke-Compose "exec -T postgres psql -U $user -d $new -qc ANALYZE"
    }
    catch {
        Invoke-Sql "DROP DATABASE $new" | Out-Null
        Write-Host 'The backup could not be restored; see the message above. The present data was not touched.'
        exit 1
    }
    Write-Host "The backup has $clusters clusters and schema version $revision."

    Write-Host 'Switching databases ...'
    Switch-Database $old $new
    cmd /c "docker compose $compose up -d --wait"
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'OPIP did not start with the restored data. Going back ...'
        Switch-Database $new $old
        Invoke-Compose 'up -d --wait'
        Write-Host "Not restored. OPIP runs with its previous data; the restored copy is kept as $new."
        exit 1
    }
    Write-Host "Restored in $([math]::Round($watch.Elapsed.TotalSeconds)) s."
    Write-Host "The previous data is kept as database $old. When you no longer need it:"
    Write-Host "  docker compose $compose exec postgres dropdb -U $user $old"
}
finally {
    Pop-Location
}
