$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $PSScriptRoot
$frontendDirectory = Join-Path $projectRoot 'frontend'

Push-Location $frontendDirectory
try {
    npm install
    npm run build
}
finally {
    Pop-Location
}
