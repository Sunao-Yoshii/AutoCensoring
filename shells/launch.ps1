param([Parameter(Mandatory = $true)][string]$ApplicationRoot)

$ErrorActionPreference = 'Stop'
$ApplicationRoot = $ApplicationRoot.TrimEnd('\')
$pythonw = Join-Path $ApplicationRoot '.venv\Scripts\pythonw.exe'
$staticIndex = Join-Path $ApplicationRoot 'backend\static\index.html'
$mainScript = Join-Path $ApplicationRoot 'main.py'

try {
    if (-not (Test-Path -LiteralPath $pythonw)) {
        throw 'Python実行環境が見つかりません。setup.batを先に実行してください。'
    }
    if (-not (Test-Path -LiteralPath $staticIndex)) {
        throw '画面表示に必要なファイルが見つかりません。アプリケーション一式を再取得してください。'
    }
    if (-not (Test-Path -LiteralPath $mainScript)) {
        throw 'アプリケーション本体が見つかりません。'
    }

    Start-Process `
        -FilePath $pythonw `
        -ArgumentList ('"{0}"' -f $mainScript) `
        -WorkingDirectory $ApplicationRoot `
        -WindowStyle Hidden `
        -ErrorAction Stop | Out-Null
    exit 0
}
catch {
    Write-Host "[エラー] AutoCensoringを起動できませんでした。" -ForegroundColor Red
    Write-Host $_.Exception.Message
    Write-Host '詳細はlogs\application.logを確認してください。'
    exit 1
}
