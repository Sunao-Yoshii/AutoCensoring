# AutoCensoring

AutoCensoring は、画像内のセンシティブな部位を検出し、ローカル環境でモザイク処理する Windows 向けデスクトップツールです。画像は外部サーバーへ送信せず、Python/Flask/Waitress のバックエンドと Vue 3 の画面を pywebview で表示します。

> [!IMPORTANT]
> 自動検出は完全ではありません。公開前には必ず処理結果を目視確認してください。本ツールの対象は、成人として描写された架空キャラクターのイラストです。

## 主な機能

- PNG、JPEG、WebP のドラッグ＆ドロップ
- 単一画像の検出結果プレビューと再処理
- フォルダ直下の対応画像をまとめて処理
- モザイク強度、境界、検出しきい値、モデル・クラス選択の変更
- 設定を `data/application_settings.json` に保存し、次回起動時に復元
- 元画像を変更せず、同じ階層の `Censored` フォルダへ結果を保存

## デフォルトの検出モデル

初回起動時にモデルセットアップ画面が開きます。標準の検出モデルは [EraX-NSFW-V1.0](https://huggingface.co/erax-ai/EraX-NSFW-V1.0) の `erax_nsfw_yolo11m.pt` です。YOLO11 ベースの物体検出モデルで、ライセンスは Apache-2.0 です。

[anime-nsfw-segm-yolo26](https://huggingface.co/01miku/anime-nsfw-segm-yolo26) と [NSFW_Segmentation](https://huggingface.co/NSFW-API/NSFW_Segmentation) もセットアップで取得します。各配布元のセンシティブコンテンツおよびライセンス条件を確認して利用してください。

初回のモデル導入直後は、検出クラスが未選択です。「処理設定」の「検出対象」で使用するモデルを開き、クラスを1件以上選択してください。次回からは保存済みの選択が復元されます。

取得したリビジョン、SHA-256、タスク、クラス一覧は `data/model_install.json` に記録されます。Hugging Face 側で認証が必要な場合は、起動前に `HF_TOKEN` 環境変数を設定できます。

## かんたんインストール

対応環境は 64 bit 版 Windows 11 です。Microsoft Edge WebView2 Runtime が必要ですが、通常の Windows 11 には標準で含まれています。

### CPU・GPUについて

NVIDIA 製GPUおよびNVIDIAグラフィックスドライバは必須ではありません。標準セットアップはCPU推論を使用するため、対応GPUのないWindows 11環境でも動作します。ただし、画像サイズ、モデル、CPU性能によっては検出処理に時間がかかります。

現在の標準構成では、PyTorchのCPU版とCPU版の[ONNX Runtime](https://onnxruntime.ai/docs/get-started/with-python.html)を使用します。そのため、NVIDIA製GPUと対応ドライバが導入されていても、そのままではGPUによる高速化は行われません。CUDA対応PyTorchや`onnxruntime-gpu`への置き換えは、CUDA・cuDNN・ドライバと各ライブラリの互換性確認が必要であり、現時点では正式なサポート対象外です。詳細は[PyTorchのWindows向け導入説明](https://pytorch.org/get-started/locally/)および[ONNX RuntimeのCUDA要件](https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html)を参照してください。

1. 新しい空のフォルダを作成します。
2. [`setup.bat`](https://raw.githubusercontent.com/Sunao-Yoshii/AutoCensoring/main/setup.bat) をリンク先からそのフォルダへ保存します。
3. `setup.bat` をダブルクリックします。
4. 完了後、`AutoCensoring.bat` をダブルクリックして起動します。

セットアップはアプリ本体、CPython 3.12.10、Python ライブラリを対象フォルダ内へ配置します。システムへの Python/Node.js のインストールや管理者権限は不要です。Python は CPython が NuGet で公開する 64 bit パッケージを使用し、固定した NuGet クライアントの SHA-256 も検証します。

アプリ本体の取得には既存の Git を使用し、Git がない場合だけ公式の Portable Git for Windows を `.runtime/git` へ展開します。システムへGitをインストールしたり、PATHを恒久変更したりはしません。正常終了後、単独でダウンロードした `setup.bat` は削除されます。セットアップ処理は保守しやすいよう `shells` 以下へ機能別に分割しています。

初回起動時は検出モデルのダウンロードにインターネット接続が必要です。アプリ本体のセットアップにも数 GB の Python ライブラリを取得するため、十分な空き容量と安定した回線を用意してください。

### 起動できない場合

- `setup.bat` が失敗した場合は削除されません。表示されたエラーを確認して再実行してください。
- 起動後の詳細は `logs/application.log` に記録されます。
- Windows Defender などがファイルを隔離していないか、保護の履歴を確認してください。安全性を確認せず除外設定へ追加することは推奨しません。
- WebView2 がない場合は、Microsoft 公式の [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) を導入してください。

## 使い方

1. `AutoCensoring.bat` をダブルクリックします。
2. 初回のみ、検出モデルの導入後に「検出対象」でクラスを選択します。
3. 画像、または画像を含むフォルダを画面へドラッグ＆ドロップします。
4. 単一画像ではプレビューと設定を確認し、必要なら「再処理」を実行します。
5. 保存すると元画像と同じ階層の `Censored` フォルダへ出力されます。

フォルダ処理は直下の対応画像だけを順次処理します。未検出画像は `Censored/未検出`、処理レポートは `Censored/processing_report.json` へ出力されます。AVIF、動画、サブフォルダの再帰処理には対応していません。

## コマンドプロンプトからの実行

最初に GUI でモデルを導入し、検出クラスを1件以上選んで処理設定を保存してください。以降は GUI を開かずに [AutoCensoring-CUI.bat](AutoCensoring-CUI.bat) から実行できます。

画像またはフォルダのフルパスを1つだけ指定します。以下の例ではアプリを `D:\Projects\AutoCensoring` に配置しています。作業フォルダはどこでも構いません。

```bat
"D:\Projects\AutoCensoring\AutoCensoring-CUI.bat" "D:\Images\サンプル 01.png"
"D:\Projects\AutoCensoring\AutoCensoring-CUI.bat" "D:\Images\処理対象"
```

- 実行開始時に `data/application_settings.json` からモデル、検出クラス、数値設定を読み取ります。設定の保存やモデルの自動導入は行いません。
- **画像1枚**は検出時のみ、元画像と同じ階層の `Censored` に同名で保存します。未検出時はファイルを作成せず、以前の出力も変更しません。
- **フォルダ**は直下の PNG・JPEG・WebP を順番に処理します。検出時は `Censored`、未検出時は `Censored\未検出` に保存し、`Censored\processing_report.json` に結果を記録します。
- 出力先の同名ファイルは上書きされます。元画像は変更しません。別の bat から呼び出す場合は先頭に `call` を付けてください。

| 終了コード（`ERRORLEVEL`） | 意味 |
| --- | --- |
| 0 | 正常終了。未検出も含む |
| 1 | 処理失敗、フォルダ内の一部失敗、または対象画像なし |
| 2 | 引数の数、パス、画像形式の誤り |
| 3 | Python 実行環境がない、または GUI の保存設定・選択モデルを使用できない |

## 開発者向けセットアップ

開発には 64 bit 版 Python 3.12、Node.js 22 以上、npm が必要です。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Set-Location frontend
npm ci
Set-Location ..
.\scripts\build_frontend.ps1
```

Vue のビルド結果は `backend/static` へ出力され、利用者向けセットアップで Node.js を不要にするためリポジトリにも収録します。画面を変更した場合は、ビルド成果物も同じコミットへ含めてください。

### 開発モード

```powershell
.\scripts\run_development.ps1
```

バックエンドは `127.0.0.1:5000`、Vite は `127.0.0.1:5173` で起動します。終了するには `Ctrl+C` を押します。バックエンドだけなら `python -m backend.app`、フロントエンドだけなら `frontend` ディレクトリで `npm run dev` を実行できます。

### 本番相当モード

```powershell
.\scripts\build_frontend.ps1
python main.py
```

Waitress は利用可能な動的ポートへ `127.0.0.1` 限定でバインドされます。API の準備完了後、外部ブラウザではなく pywebview ウインドウが開きます。

### Windows バイナリのビルド

```powershell
.\scripts\build_binary.ps1
```

成果物は `dist/AutoCensoring` です。利用者にはこのフォルダ全体を配布し、`AutoCensoring.exe` だけを取り出さないでください。配布先に Python と Node.js は不要です。

依存関係と Vue を準備済みの場合は再インストールを省略できます。

```powershell
.\scripts\build_binary.ps1 -SkipDependencyInstall -SkipFrontendBuild
```

`-CreateArchive` を付けると `release/AutoCensoring-windows-x64.zip` も生成します。配布物へ開発環境の `data`、`logs`、ダウンロード済みファイルは含まれません。

### テスト

```powershell
python -m pytest
Set-Location frontend
npm test
npm run build
```

## デバッグログ

モデル導入や画像処理の停止位置を調べる場合は、PowerShell でデバッグログを有効にします。

```powershell
$env:AUTOCENSORING_LOG_LEVEL = 'DEBUG'
$env:AUTOCENSORING_WEBVIEW_DEBUG = 'true'
.\.venv\Scripts\python.exe main.py
```

バックエンドログは `logs/application.log` に出力されます。画面側は自動表示される開発者ツールのコンソールへ `[AutoCensoring][ModelInstallation]` または `[AutoCensoring][ImageProcessing]` で始まるログを出力します。ファイル内容そのものはログへ出力しません。

確認後は環境変数を戻してください。

```powershell
$env:AUTOCENSORING_LOG_LEVEL = 'INFO'
$env:AUTOCENSORING_WEBVIEW_DEBUG = 'false'
```

## 現段階で対象外の機能

AVIF、動画、フォルダ再帰処理、SQLite、履歴、自動更新、GUI インストーラー生成は対象外です。

## 更新履歴

### 2026-12-20-03

- GUI の保存設定を使って画像1枚またはフォルダを処理できる [AutoCensoring-CUI.bat](AutoCensoring-CUI.bat) を追加しました。コマンドプロンプトからフルパスを1つ指定して実行できます。

### 2026-12-20-02

- 画面の再読み込み後に画像やフォルダをドロップしても反応しなくなる問題と、ドロップ後も受付中の強調表示が残る問題を修正しました。
- 起動直後に画像をドロップした場合は、モデルと設定を読み込んでから処理します。検出クラスが未選択の場合は、元画像を表示したままクラスを選んで「再処理」できます。

### 2026-12-20-01

- 処理設定を変更した直後にアプリを閉じると、変更が保存されないことがある問題を修正しました。通常終了時は自動保存の待ち時間を省き、保存中の変更があれば最新の設定まで書き込んでから終了します。
- 保存を確認できない場合は、終了をキャンセルして再試行するか、保存せずに終了するかを選べます。
