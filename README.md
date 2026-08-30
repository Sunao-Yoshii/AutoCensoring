# AutoCensoring

AutoCensoring は、ローカル画像向け自動モザイク処理ツールです。Python/Flask/Waitress のローカルバックエンドとVue 3のpywebview画面で動作し、画像を外部サーバーへ送信しません。

## 初回モデルセットアップ

モデルが未導入の場合は、起動直後に初回セットアップ画面が表示されます。必要なモデルはHugging Face上の3リポジトリから自動取得され、検証後に配布元別の`data/lib`サブディレクトリへ配置されます。

取得時点のリビジョン、SHA-256、タスク、クラス一覧は`data/model_install.json`へ記録されます。旧方式で導入したモデルは`data/lib/legacy`へ保持され、旧ZIPも自動削除されません。Hugging Face側で認証が必要な場合は、起動前に`HF_TOKEN`環境変数を設定できます。

## 動作環境

- Windows 11
- Python 3.12
- Node.js 22 以上および npm
- Microsoft Edge WebView2 Runtime

## セットアップ

PowerShell でプロジェクトルートから実行します。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Set-Location frontend
npm install
Set-Location ..
```

## Vue のビルド

```powershell
.\scripts\build_frontend.ps1
```

ビルド結果は `backend/static` に出力されます。ビルド前に本番相当モードを起動すると、必要なファイルがないことを示すエラーがログに記録されます。

## 開発モード

先に一度 Vue をビルドしたうえで、次のスクリプトを実行します。バックエンドは `127.0.0.1:5000`、Vite は `127.0.0.1:5173` で起動します。

```powershell
.\scripts\run_development.ps1
```

終了するには `Ctrl+C` を押します。バックエンドだけを確認する場合は `python -m backend.app`、フロントエンドだけを起動する場合は `frontend` ディレクトリで `npm run dev` を実行できます。

## 本番相当モード

```powershell
.\scripts\build_frontend.ps1
python main.py
```

Waitress は利用可能な動的ポートへ `127.0.0.1` 限定でバインドされます。API の準備完了後、外部ブラウザではなく pywebview ウインドウが開きます。ログは `logs/application.log` に保存されます。

## Windows バイナリのビルド

ビルド用PCには64 bit版Python 3.12、Node.js 22以上、npmが必要です。PowerShellで次を実行すると、Vueのビルド後にPyInstallerのone-folder配布物を生成し、パッケージ内のPythonだけで自己診断を行います。

```powershell
.\scripts\build_binary.ps1
```

成果物は`dist/AutoCensoring`です。利用者にはこのフォルダ全体を配布し、`AutoCensoring.exe`だけを取り出さないでください。配布先にPythonとNode.jsは不要です。Windows 11とMicrosoft Edge WebView2 Runtimeは必要です。初回起動時のモデル取得にはインターネット接続が必要で、モデル、manifest、ログは実行ファイル横の`data`と`logs`へ作成されます。

既に依存関係とVueを準備済みの場合は、再インストールを省略できます。

```powershell
.\scripts\build_binary.ps1 -SkipDependencyInstall -SkipFrontendBuild
```

`-CreateArchive`を付けると`release/AutoCensoring-windows-x64.zip`も生成します。配布物へ開発環境の`data`、`logs`、ダウンロード済みファイルは含まれません。

## テスト

Vue をビルドしてから実行します。

```powershell
python -m pytest
```

フロントエンドの単体テストと本番ビルドも個別に確認できます。

```powershell
Set-Location frontend
npm test
npm run build
```

## 画像処理

起動後、PNG、JPEG、WebP画像または画像を含むフォルダを画面へドラッグ＆ドロップします。単一画像は検出後のプレビューを確認してから、元画像と同じ階層の `Censored` フォルダへ保存できます。フォルダは直下の対応画像だけを順次処理し、未検出画像を `Censored/未検出`、処理レポートを `Censored/processing_report.json` へ出力します。元画像は変更しません。

処理設定を変更した場合は「再処理」でプレビューへ反映します。複数のセグメンテーションモデルも選択できます。

モデル・検出クラスの有効状態と、モザイク、境界、検出に関する設定値は、変更後に`data/application_settings.json`へ自動保存され、次回起動時に復元されます。保存後にモデルが削除または置換された場合、存在しないモデルとクラスの選択だけが除外されます。設定ファイルが破損している場合は起動を妨げず、初期値へ戻します。

## モデルインストールのデバッグログ

モデルZIPをドロップした後の停止位置を調べる場合は、PowerShellでログレベルをDEBUGにして起動します。

```powershell
$env:AUTOCENSORING_LOG_LEVEL = 'DEBUG'
$env:AUTOCENSORING_WEBVIEW_DEBUG = 'true'
python main.py
```

バックエンドログは `logs/application.log` に出力されます。リポジトリ情報取得、ファイルダウンロード、ハッシュ検証、モデル読込検証、正式配置、manifest作成の進行を追跡できます。

画面側は自動表示される開発者ツールのコンソールへ `[AutoCensoring][ModelInstallation]` または `[AutoCensoring][ImageProcessing]` で始まるログを出力します。セットアップジョブ、画像処理API応答、フォルダ処理の進捗を確認できます。ファイル内容は出力しません。

確認後は、必要に応じて環境変数を標準のINFOへ戻します。

```powershell
$env:AUTOCENSORING_LOG_LEVEL = 'INFO'
$env:AUTOCENSORING_WEBVIEW_DEBUG = 'false'
```

## 現段階で対象外の機能

AVIF・動画・フォルダ再帰処理、SQLite、設定永続化、履歴、自動更新、インストーラー生成は対象外です。
