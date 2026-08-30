param([Parameter(Mandatory = $true)][string]$ApplicationRoot)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\common.ps1')

$nugetVersion = '7.9.0'
$nugetUrl = "https://dist.nuget.org/win-x86-commandline/v$nugetVersion/nuget.exe"
$nugetHash = '992D70CAC5B06C38EFEC91806CABA64CDCC07E6D963A0959DBBBAF264D33B800'
$pythonVersion = '3.12.10'
$runtimeRoot = Join-Path $ApplicationRoot '.runtime'
$nugetPath = Join-Path $runtimeRoot 'nuget.exe'
$pythonPath = Join-Path $runtimeRoot 'python\tools\python.exe'

if (-not (Test-Path -LiteralPath $nugetPath)) {
    Write-SetupStep "NuGetクライアント $nugetVersion をダウンロードしています"
    Invoke-VerifiedDownload -Uri $nugetUrl -Destination $nugetPath -Sha256 $nugetHash
}
elseif ((Get-FileSha256 -Path $nugetPath) -ne $nugetHash) {
    throw "既存のNuGet ${nugetVersion}がSHA-256検証に失敗しました。"
}

if (-not (Test-Path -LiteralPath $pythonPath)) {
    Write-SetupStep "NuGetからCPython ${pythonVersion}を配置しています"
    Invoke-CheckedCommand -FilePath $nugetPath -Arguments @(
        'install', 'python', '-Version', $pythonVersion,
        '-ExcludeVersion', '-OutputDirectory', $runtimeRoot,
        '-Source', 'https://api.nuget.org/v3/index.json',
        '-NonInteractive', '-DirectDownload', '-NoHttpCache'
    )
}

if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw "Pythonが所定の場所に配置されませんでした: $pythonPath"
}
