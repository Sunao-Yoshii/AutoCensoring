param(
    [Parameter(Mandatory = $true)][string]$ApplicationRoot
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$ApplicationRoot = $ApplicationRoot.TrimEnd('\')

. (Join-Path $PSScriptRoot 'common.ps1')
. (Join-Path $PSScriptRoot 'git\install_git.ps1')

try {
    Write-Host 'AutoCensoring セットアップ' -ForegroundColor Cyan
    Write-Host "インストール先: $ApplicationRoot"

    $localInstaller = Join-Path $ApplicationRoot 'shells\InstallAutoCensoring.ps1'
    if (Test-Path -LiteralPath (Join-Path $ApplicationRoot 'main.py')) {
        if (-not (Test-Path -LiteralPath $localInstaller)) {
            throw 'セットアップ本体が見つかりません。リポジトリ一式を再取得してください。'
        }
        & $localInstaller -SourceRoot $ApplicationRoot -ApplicationRoot $ApplicationRoot
        exit 0
    }

    $allowedNames = @('setup.bat', 'shells', '.runtime')
    $unexpected = Get-ChildItem -LiteralPath $ApplicationRoot -Force |
        Where-Object { $_.Name -notin $allowedNames }
    if ($unexpected) {
        throw "インストール先が空ではありません（$($unexpected.Name -join ', ')）。setup.batを空のフォルダへ移動してください。"
    }

    $git = Get-AutoCensoringGit -ApplicationRoot $ApplicationRoot
    $temporaryRoot = Join-Path ([System.IO.Path]::GetTempPath()) (
        'AutoCensoring-Clone-' + [guid]::NewGuid().ToString('N')
    )
    $sourceRoot = Join-Path $temporaryRoot 'source'

    try {
        Write-SetupStep 'AutoCensoring本体をGitHubから取得しています'
        Invoke-CheckedCommand -FilePath $git -Arguments @(
            'clone', '--depth', '1', '--branch', 'main',
            'https://github.com/Sunao-Yoshii/AutoCensoring.git', $sourceRoot
        )

        $installer = Join-Path $sourceRoot 'shells\InstallAutoCensoring.ps1'
        if (-not (Test-Path -LiteralPath $installer)) {
            throw '取得したリポジトリにセットアップ本体が含まれていません。'
        }
        & $installer -SourceRoot $sourceRoot -ApplicationRoot $ApplicationRoot
    }
    finally {
        if (Test-Path -LiteralPath $temporaryRoot) {
            Remove-Item -LiteralPath $temporaryRoot -Recurse -Force
        }
    }

    exit 0
}
catch {
    Write-Host "`n[エラー] セットアップに失敗しました。" -ForegroundColor Red
    Write-Host $_.Exception.Message
    Write-Host 'setup.batは削除していません。問題を解消してから再実行してください。'
    exit 1
}
