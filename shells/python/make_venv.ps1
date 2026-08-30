param(
    [Parameter(Mandatory = $true)][string]$ApplicationRoot,
    [Parameter(Mandatory = $true)][string]$PythonPath
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\common.ps1')

$venvRoot = Join-Path $ApplicationRoot '.venv'
$venvPython = Join-Path $venvRoot 'Scripts\python.exe'

if (-not (Test-Path -LiteralPath $venvPython)) {
    Write-SetupStep 'ローカルPython環境を作成しています'
    Invoke-CheckedCommand -FilePath $PythonPath -Arguments @('-m', 'venv', $venvRoot)
}

Write-SetupStep 'Pythonライブラリをインストールしています'
Invoke-CheckedCommand -FilePath $venvPython -Arguments @(
    '-m', 'pip', 'install', '--disable-pip-version-check',
    '--requirement', (Join-Path $ApplicationRoot 'requirements.txt')
)
