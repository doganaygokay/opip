<#
.SYNOPSIS
    Builds the interface on this computer and turns it into the frontend image inside OpenShift, for
    clusters whose build pods cannot download npm packages (deploy/openshift/README.md).
.DESCRIPTION
    1. npm ci and npm run build in frontend/ (needs Node.js 24 and access to the npm registry).
    2. Prepares a folder with deploy/openshift/build/frontend-prebuilt.Dockerfile, nginx/ and dist/.
    3. Unless -StageOnly: oc start-build opip-frontend-prebuilt --from-dir=<folder> --follow, which
       writes opip-frontend:<tag of the BuildConfig> in the current oc project.
    Step 3 talks to the cluster oc is logged in to: the script shows it and asks before going on.
.PARAMETER StageOnly
    Stop after step 2 and print the folder. Nothing goes to a cluster.
#>
param([switch]$StageOnly, [string]$Stage = (Join-Path ([IO.Path]::GetTempPath()) 'opip-frontend-prebuilt'))
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
function Invoke-Checked {
    $command, $rest = $args
    & $command @rest
    if ($LASTEXITCODE -ne 0) { throw "$command failed" }
}

Push-Location (Join-Path $root 'frontend')
try {
    Write-Host '== Building the interface =='
    Invoke-Checked npm ci --no-audit --no-fund
    Invoke-Checked npm run build
}
finally { Pop-Location }

Write-Host "== Preparing $Stage =="
if (Test-Path $Stage) { Remove-Item -Recurse -Force $Stage }
New-Item -ItemType Directory -Force $Stage | Out-Null
Copy-Item (Join-Path $root 'deploy/openshift/build/frontend-prebuilt.Dockerfile') (Join-Path $Stage 'Dockerfile')
Copy-Item -Recurse (Join-Path $root 'frontend/nginx') (Join-Path $Stage 'nginx')
Copy-Item -Recurse (Join-Path $root 'frontend/dist') (Join-Path $Stage 'dist')
if ($StageOnly) { Write-Host "Prepared: $Stage"; return }

$server = (oc whoami --show-server); $project = (oc project -q)
if ($LASTEXITCODE -ne 0 -or -not $project) { throw 'oc is not logged in; run oc login first.' }
$answer = Read-Host "Build opip-frontend in project '$project' on $server? (yes/no)"
if ($answer -ne 'yes') { Write-Host 'Stopped; nothing was sent.'; return }
Invoke-Checked oc start-build opip-frontend-prebuilt "--from-dir=$Stage" --follow
Write-Host 'Done. Restart the frontend to use the new image: oc rollout restart deployment/opip-frontend'
