"""Synchronous command-line processing with the saved desktop settings."""

import logging
import os
from pathlib import Path
import sys

from backend.application.application_settings_service import ApplicationSettingsService
from backend.application.directory_processing_service import DirectoryProcessingService
from backend.application.image_processing_service import ImageProcessingService
from backend.application.model_discovery_service import ModelDiscoveryService
from backend.domain.processing_error import ProcessingError
from backend.domain.processing_settings import ProcessingSettings
from backend.infrastructure.application_paths import ApplicationPaths
from backend.infrastructure.application_settings_repository import ApplicationSettingsRepository
from backend.infrastructure.image_repository import SUPPORTED_SUFFIXES
from backend.infrastructure.native_path_registry import NativePathRegistry


def _single(source: Path, settings: ProcessingSettings, service: ImageProcessingService) -> int:
    # Use the GUI renderer directly so the GUI's live preview is never cleaned up.
    _, image_format, metadata, output, regions = service.render(source, settings)
    if not regions:
        print(f"未検出のため保存しませんでした。 {source}")
        return 0
    destination = service.images.output_path(source)
    service.images.save(output, destination, image_format, metadata)
    print(f"保存完了（検出領域 {regions} 件） {destination}")
    return 0


def _directory(input_id: str, settings: ProcessingSettings, service: ImageProcessingService) -> int:
    directory = DirectoryProcessingService(service.registry, service)
    last_count = 0

    def progress(count, name, censored, undetected, failed):
        nonlocal last_count
        if count > last_count:
            print(f"[{count} 件完了] {name}  処理済み {censored} / 未検出 {undetected} / 失敗 {failed}")
            last_count = count

    report = directory.process(input_id, settings, progress)
    print(f"処理レポート {report['reportPath']}")
    for failure in report["failures"]:
        print(f"{failure['filename']}  {failure['message']}", file=sys.stderr)
    return 1 if report["failedFiles"] else 0


def main(args: list[str]) -> int:
    if len(args) != 1 or not Path(args[0]).is_absolute():
        print('使い方 AutoCensoring-CUI.bat "画像またはフォルダのフルパス"', file=sys.stderr)
        return 2

    registry = NativePathRegistry()
    try:
        entry = registry.register(args[0])
    except (OSError, ValueError, RuntimeError):
        print(f"入力先が存在しないか、アクセスできません。 {args[0]}", file=sys.stderr)
        return 2
    if entry.input_type == "file" and entry.path.suffix.lower() not in SUPPORTED_SUFFIXES:
        print("対応する画像形式は PNG、JPEG、WebP です。", file=sys.stderr)
        return 2

    paths = ApplicationPaths.for_runtime()
    discovery = ModelDiscoveryService(paths)
    preferences = ApplicationSettingsService(discovery, ApplicationSettingsRepository(paths))
    try:
        settings = ProcessingSettings.from_dict(preferences.require_saved())
    except (ProcessingError, OSError, OverflowError) as error:
        print(f"保存設定を使用できません。 {error}", file=sys.stderr)
        for detail in getattr(error, "details", []):
            print(f"{detail['field']}  {detail['message']}", file=sys.stderr)
        print("GUI でモデル・検出クラスと設定値を確認し、保存してから再実行してください。", file=sys.stderr)
        return 3

    print(f"処理対象 {entry.path}")
    for selection in settings.model_selections:
        print(f"使用モデル {selection.model_id}  クラス {list(selection.class_ids)}")
    service = ImageProcessingService(registry, paths, discovery=discovery)
    try:
        if entry.input_type == "file":
            return _single(entry.path, settings, service)
        return _directory(entry.input_id, settings, service)
    except (ProcessingError, OSError) as error:
        print(f"処理に失敗しました。 {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    os.environ["YOLO_OFFLINE"] = "true"
    logging.getLogger("backend").addHandler(logging.NullHandler())
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="backslashreplace")
    sys.exit(main(sys.argv[1:]))
