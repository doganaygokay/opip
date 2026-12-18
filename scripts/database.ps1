# Shared by backup.ps1 and restore.ps1. Expects $Load.
$compose = if ($Load) { '-p opip-load -f compose.yaml -f compose.load.yaml' } else { '' }

function Invoke-Compose([string]$Arguments) {
    cmd /c "docker compose $compose $Arguments"
    if ($LASTEXITCODE -ne 0) { throw "failed: docker compose $Arguments" }
}

# The names are in the container; the password is not needed inside it.
$names = (cmd /c "docker compose $compose exec -T postgres printenv POSTGRES_USER POSTGRES_DB") -split '\s+'
if ($LASTEXITCODE -ne 0) { throw 'The database is not running. Start it with: docker compose up -d' }
$user, $database = $names[0], $names[1]
foreach ($name in $user, $database) {
    if ($name -notmatch '^[A-Za-z0-9_]+$') { throw "Unexpected database name or user: $name" }
}
