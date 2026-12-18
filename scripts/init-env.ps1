<#
.SYNOPSIS
    Creates .env from .env.example with a random database password.
    Does nothing when .env already exists.
#>
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$target = Join-Path $root '.env'

if (Test-Path $target) {
    Write-Host '.env already exists; left unchanged.'
    exit 0
}

$bytes = New-Object byte[] 24
$generator = [Security.Cryptography.RandomNumberGenerator]::Create()
$generator.GetBytes($bytes)
$generator.Dispose()
$password = -join ($bytes | ForEach-Object { $_.ToString('x2') })

$content = [IO.File]::ReadAllText((Join-Path $root '.env.example'))
$content = $content -replace '(?m)^OPIP_DB_PASSWORD=.*$', "OPIP_DB_PASSWORD=$password"
# WriteAllText emits UTF-8 without a BOM; Compose would read a BOM as part of the first line.
[IO.File]::WriteAllText($target, $content)
Write-Host 'Created .env with a generated database password.'
