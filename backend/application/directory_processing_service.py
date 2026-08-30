"""Sequential non-recursive directory image processing."""

import logging
from datetime import datetime
from pathlib import Path

from backend.application.image_processing_service import ImageProcessingService
from backend.domain.processing_error import ProcessingError
from backend.domain.processing_settings import ProcessingSettings
from backend.infrastructure.image_repository import ImageRepository
from backend.infrastructure.native_path_registry import NativePathRegistry
from backend.infrastructure.processing_report_repository import ProcessingReportRepository

LOGGER = logging.getLogger(__name__)


class DirectoryProcessingService:
    """Inspect and sequentially process direct image children of one directory."""

    def __init__(self, registry: NativePathRegistry, image_service: ImageProcessingService):
        self.registry, self.image_service = registry, image_service
        self.images, self.reports = ImageRepository(), ProcessingReportRepository()

    def inspect(self, input_id: str, discard_single_result: bool = True) -> dict:
        """Return direct target count and fixed output path."""

        source = self.registry.get(input_id, "directory").path
        if discard_single_result:
            self.image_service.discard_single_result()
        files = self.images.list_directory_images(source)
        LOGGER.debug("Directory inspected: source=%s targetFiles=%d", source, len(files))
        return {"sourceDirectory": str(source), "outputDirectory": str(source / "Censored"),
                "targetFileCount": len(files)}

    def process(self, input_id: str, settings: ProcessingSettings, update) -> dict:
        """Process files sequentially, segregate undetected images, and report failures."""

        source = self.registry.get(input_id, "directory").path
        files = self.images.list_directory_images(source)
        if not files:
            raise ProcessingError("NO_TARGET_IMAGES", "対象画像がありません。")
        output = source / "Censored"
        undetected = output / "未検出"
        started = datetime.now().astimezone().isoformat(timespec="seconds")
        censored_count = undetected_count = failed_count = 0
        failures = []
        LOGGER.info("Directory processing started: source=%s files=%d settings=%s", source, len(files), settings.to_dict())
        for index, path in enumerate(files, 1):
            LOGGER.debug("Directory file processing started: index=%d total=%d source=%s", index, len(files), path)
            update(index - 1, path.name, censored_count, undetected_count, failed_count)
            try:
                _, image_format, metadata, rendered, regions = self.image_service.render(path, settings)
                if regions:
                    self.images.save(rendered, output / path.name, image_format, metadata)
                    (undetected / path.name).unlink(missing_ok=True)
                    censored_count += 1
                else:
                    self.images.copy_undetected(path, undetected / path.name)
                    (output / path.name).unlink(missing_ok=True)
                    undetected_count += 1
            except ProcessingError as error:
                failed_count += 1
                failures.append({"filename": path.name, "sourcePath": str(path), "stage": error.stage,
                                 "errorCode": error.code, "message": str(error)})
                LOGGER.exception("Directory image failed: %s", path)
            except Exception as error:
                failed_count += 1
                failures.append({"filename": path.name, "sourcePath": str(path), "stage": "unknown",
                                 "errorCode": "IMAGE_PROCESSING_FAILED",
                                 "message": "画像の処理中に予期しないエラーが発生しました。"})
                LOGGER.exception("Unexpected directory image failure: %s", path)
            update(index, path.name, censored_count, undetected_count, failed_count)
            LOGGER.debug("Directory file processing finished: index=%d censored=%d undetected=%d failed=%d",
                         index, censored_count, undetected_count, failed_count)
        report = {"schemaVersion": 1, "sourceDirectory": str(source), "outputDirectory": str(output),
                  "startedAt": started, "completedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
                  "totalFiles": len(files), "censoredFiles": censored_count,
                  "undetectedFiles": undetected_count, "failedFiles": failed_count,
                  "settings": settings.to_dict(), "failures": failures}
        report_path = self.reports.write(output, report)
        LOGGER.info("Directory processing completed: source=%s report=%s censored=%d undetected=%d failed=%d",
                    source, report_path, censored_count, undetected_count, failed_count)
        return {**report, "status": "completed", "reportPath": str(report_path)}
