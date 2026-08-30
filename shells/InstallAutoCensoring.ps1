param(
    [Parameter(Mandatory = $true)][string]$SourceRoot,
    [Parameter(Mandatory = $true)][string]$ApplicationRoot
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$SourceRoot = $SourceRoot.TrimEnd('\')
$ApplicationRoot = $ApplicationRoot.TrimEnd('\')

. (Join-Path $PSScriptRoot 'common.ps1')

try {
    if ($SourceRoot -ne $ApplicationRoot) {
        Write-SetupStep 'アプリケーション本体を配置しています'
        Get-ChildItem -LiteralPath $SourceRoot -Force |
            Where-Object { $_.Name -ne 'setup.bat' } |
            Copy-Item -Destination $ApplicationRoot -Recurse -Force
    }
    else {
        Write-Host 'アプリケーション本体は配置済みです。取得を省略します。'
    }

    $pythonInstaller = Join-Path $ApplicationRoot 'shells\python\install_python.ps1'
    $environmentInstaller = Join-Path $ApplicationRoot 'shells\python\make_venv.ps1'
    if (-not (Test-Path -LiteralPath $pythonInstaller) -or
        -not (Test-Path -LiteralPath $environmentInstaller)) {
        throw 'Pythonセットアップスクリプトが見つかりません。'
    }

    & $pythonInstaller -ApplicationRoot $ApplicationRoot
    $python = Join-Path $ApplicationRoot '.runtime\python\tools\python.exe'

    & $environmentInstaller -ApplicationRoot $ApplicationRoot -PythonPath $python
    $venvPython = Join-Path $ApplicationRoot '.venv\Scripts\python.exe'

    Write-SetupStep 'アプリケーションの自己診断を実行しています'
    Invoke-CheckedCommand -FilePath $venvPython -Arguments @(
        (Join-Path $ApplicationRoot 'main.py'), '--self-test'
    )

    Write-Host "`nセットアップが完了しました。" -ForegroundColor Green
    Write-Host 'AutoCensoring.batをダブルクリックして起動してください。'
}
catch {
    Write-Host "`n[エラー] セットアップ処理に失敗しました。" -ForegroundColor Red
    Write-Host $_.Exception.Message
    throw
}
