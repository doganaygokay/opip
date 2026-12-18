<#
.SYNOPSIS
    Saves the database to a file. OPIP keeps running.
.DESCRIPTION
    The file holds everything OPIP stores: clusters, measurements, events, forecasts and
    recommendations. It is checked after writing. Not included: .env with the database password, and
    the metric files below data\.
.PARAMETER Folder
    Where the file goes. Default: backups\ in the project, which Git ignores. A copy on another disk
    is what protects against a broken disk.
.PARAMETER Keep
    Deletes the oldest backups in the folder above this number. Default: keeps all.
.PARAMETER Load
    Uses the load test stack instead.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\backup.ps1 -Folder D:\opip-backups -Keep 14
#>
param(
    [string]$Folder = 'backups',
    [ValidateRange(0, 1000)][int]$Keep = 0,
    [switch]$Load
)
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    . "$PSScriptRoot\database.ps1"
    New-Item -ItemType Directory -Force $Folder | Out-Null
    $Folder = (Resolve-Path $Folder).Path
    $file = Join-Path $Folder "opip-$([DateTime]::UtcNow.ToString('yyyyMMdd-HHmmss')).dump"
    $partial = "$file.partial"
    $watch = [Diagnostics.Stopwatch]::StartNew()
    try {
        # cmd writes the bytes as they are; redirection in PowerShell 5 would damage them.
        cmd /c "docker compose $compose exec -T postgres pg_dump -U $user -d $database -Fc -Z3 > `"$partial`""
        if ($LASTEXITCODE -ne 0) { throw 'pg_dump failed; see the message above' }
        cmd /c "docker compose $compose exec -T postgres pg_restore -f /dev/null < `"$partial`""
        if ($LASTEXITCODE -ne 0) { throw 'the file cannot be read back' }
        Move-Item $partial $file
    }
    finally {
        if (Test-Path $partial) { Remove-Item $partial }
    }
    $size = [math]::Round((Get-Item $file).Length / 1MB, 1)
    Write-Host "Saved $file ($size MB, $([math]::Round($watch.Elapsed.TotalSeconds)) s)"

    if ($Keep) {
        Get-ChildItem $Folder -Filter 'opip-????????-??????.dump' | Sort-Object Name -Descending |
            Select-Object -Skip $Keep | ForEach-Object {
                Remove-Item $_.FullName
                Write-Host "Deleted old backup $($_.Name)"
            }
    }
}
finally {
    Pop-Location
}
