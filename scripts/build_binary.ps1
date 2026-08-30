[CmdletBinding()]
param(
    [string]$PythonExecutable = "",
    [switch]$SkipDependencyInstall,
    [switch]$SkipFrontendBuild,
    [switch]$SkipSelfTest,
    [switch]$CreateArchive
)

$ErrorActionPreference = 'Stop'

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$frontendDirectory = Join-Path $projectRoot 'frontend'
$distDirectory = Join-Path $projectRoot 'dist'
$applicationDirectory = Join-Path $distDirectory 'AutoCensoring'
$executablePath = Join-Path $applicationDirectory 'AutoCensoring.exe'
$specPath = Join-Path $projectRoot 'AutoCensoring.spec'
$requirementsPath = Join-Path $projectRoot 'requirements-build.txt'

function Resolve-BuildPython {
    if ($PythonExecutable) {
        return (Get-Command $PythonExecutable -ErrorAction Stop).Source
    }

    $virtualEnvironmentPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
    if (Test-Path -LiteralPath $virtualEnvironmentPython -PathType Leaf) {
        return $virtualEnvironmentPython
    }

    return (Get-Command 'python' -ErrorAction Stop).Source
}

function Assert-ChildPath {
    param(
        [Parameter(Mandatory)] [string]$Candidate,
        [Parameter(Mandatory)] [string]$Parent
    )

    $fullCandidate = [System.IO.Path]::GetFullPath($Candidate)
    $fullParent = [System.IO.Path]::GetFullPath($Parent).TrimEnd('\') + '\'
    if (-not $fullCandidate.StartsWith($fullParent, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing to operate outside the project directory: $fullCandidate"
    }
}

$buildPython = Resolve-BuildPython
$pythonVersion = & $buildPython -c "import platform, sys; print(f'{sys.version_info.major}.{sys.version_info.minor} {platform.machine()}')"
if ($LASTEXITCODE -ne 0) {
    throw 'Python could not be started.'
}
if ($pythonVersion -ne '3.12 AMD64') {
    throw "64 bit Python 3.12 is required for a reproducible x64 build. Found: $pythonVersion"
}

Write-Host "[1/5] Build environment: Python $pythonVersion"

if (-not $SkipDependencyInstall) {
    Write-Host '[2/5] Installing pinned runtime and build dependencies...'
    & $buildPython -m pip install -r $requirementsPath
    if ($LASTEXITCODE -ne 0) {
        throw 'Dependency installation failed.'
    }
}
else {
    Write-Host '[2/5] Dependency installation skipped.'
}

if (-not $SkipFrontendBuild) {
    Write-Host '[3/5] Building the Vue frontend...'
    Push-Location $frontendDirectory
    try {
        npm install
        if ($LASTEXITCODE -ne 0) {
            throw 'npm install failed.'
        }
        npm run build
        if ($LASTEXITCODE -ne 0) {
            throw 'Frontend build failed.'
        }
    }
    finally {
        Pop-Location
    }
}
else {
    Write-Host '[3/5] Frontend build skipped.'
}

$frontendIndex = Join-Path $projectRoot 'backend\static\index.html'
if (-not (Test-Path -LiteralPath $frontendIndex -PathType Leaf)) {
    throw 'Frontend output is missing. Build the frontend before packaging.'
}

Write-Host '[4/5] Creating the standalone Windows distribution...'
$originalHuggingFaceHome = $env:HF_HOME
$env:HF_HOME = Join-Path $projectRoot 'build\huggingface-cache'
Push-Location $projectRoot
try {
    & $buildPython -m PyInstaller --noconfirm --clean $specPath
    if ($LASTEXITCODE -ne 0) {
        throw 'PyInstaller build failed.'
    }
}
finally {
    Pop-Location
    $env:HF_HOME = $originalHuggingFaceHome
}

if (-not (Test-Path -LiteralPath $executablePath -PathType Leaf)) {
    throw "Executable was not generated: $executablePath"
}
if (Test-Path -LiteralPath (Join-Path $applicationDirectory 'data')) {
    throw 'The distribution unexpectedly contains project model data.'
}

if (-not $SkipSelfTest) {
    Write-Host '[5/5] Running the packaged self-test with Python removed from PATH...'
    $originalPath = $env:PATH
    try {
        $env:PATH = Join-Path $env:SystemRoot 'System32'
        $selfTestProcess = Start-Process `
            -FilePath $executablePath `
            -ArgumentList '--self-test' `
            -WorkingDirectory $applicationDirectory `
            -WindowStyle Hidden `
            -Wait `
            -PassThru
        if ($selfTestProcess.ExitCode -ne 0) {
            throw "Packaged self-test failed with exit code $($selfTestProcess.ExitCode)."
        }

        $selfTestLogDirectory = Join-Path $applicationDirectory 'logs'
        $selfTestLog = Join-Path $selfTestLogDirectory 'application.log'
        Assert-ChildPath -Candidate $selfTestLog -Parent $applicationDirectory
        if (Test-Path -LiteralPath $selfTestLog -PathType Leaf) {
            Remove-Item -LiteralPath $selfTestLog -Force
        }
        if (
            (Test-Path -LiteralPath $selfTestLogDirectory -PathType Container) -and
            -not (Get-ChildItem -LiteralPath $selfTestLogDirectory -Force)
        ) {
            Remove-Item -LiteralPath $selfTestLogDirectory -Force
        }
    }
    finally {
        $env:PATH = $originalPath
    }
}
else {
    Write-Host '[5/5] Packaged self-test skipped.'
}

if ($CreateArchive) {
    $releaseDirectory = Join-Path $projectRoot 'release'
    $archivePath = Join-Path $releaseDirectory 'AutoCensoring-windows-x64.zip'
    Assert-ChildPath -Candidate $releaseDirectory -Parent $projectRoot
    New-Item -ItemType Directory -Path $releaseDirectory -Force | Out-Null
    if (Test-Path -LiteralPath $archivePath -PathType Leaf) {
        Remove-Item -LiteralPath $archivePath -Force
    }
    Compress-Archive -LiteralPath $applicationDirectory -DestinationPath $archivePath -CompressionLevel Optimal
    Write-Host "Archive: $archivePath"
}

$distributionSize = (Get-ChildItem -LiteralPath $applicationDirectory -Recurse -File |
    Measure-Object -Property Length -Sum).Sum
$distributionSizeGiB = [Math]::Round($distributionSize / 1GB, 2)
Write-Host "Build completed: $executablePath ($distributionSizeGiB GiB folder)"
Write-Host 'Distribute the entire AutoCensoring folder, not the executable alone.'
