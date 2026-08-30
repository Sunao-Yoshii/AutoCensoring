"""Single-image processing and saving orchestration."""

import logging
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image

from backend.application.model_discovery_service import ModelDiscoveryService
from backend.domain.processing_error import ProcessingError, ProcessingInProgressError
from backend.domain.processing_settings import ProcessingSettings
from backend.infrastructure.application_paths import ApplicationPaths
from backend.infrastructure.image_repository import ImageRepository
from backend.infrastructure.mask_processor import MaskProcessor
from backend.infrastructure.metadata_repository import MetadataRepository
from backend.infrastructure.model_repository import ModelRepository
from backend.infrastructure.mosaic_processor import MosaicProcessor
from backend.infrastructure.native_path_registry import NativePathRegistry
from backend.infrastructure.temporary_file_repository import TemporaryFileRepository

LOGGER = logging.getLogger(__name__)


class ProcessingCoordinator:
    """Provide the single application-wide processing slot."""

    def __init__(self): self.lock = threading.Lock()


class ImageProcessingService:
    """Process, preview, and save one trusted native image."""

    def __init__(self, registry: NativePathRegistry, paths=None, discovery=None, models=None, coordinator=None):
        self.registry = registry
        self.paths = paths or ApplicationPaths.for_runtime()
        self.discovery = discovery or ModelDiscoveryService(self.paths)
        self.models = models or ModelRepository()
        self.coordinator = coordinator or ProcessingCoordinator()
        self.images, self.metadata = ImageRepository(), MetadataRepository()
        self.masks, self.mosaic = MaskProcessor(), MosaicProcessor()
        self.temporary = TemporaryFileRepository(self.paths)
        self.results: dict[str, dict] = {}

    def process_single(self, input_id: str, settings_value: dict) -> dict:
        """Run selected models and create a temporary mosaic preview."""

        if not self.coordinator.lock.acquire(False): raise ProcessingInProgressError()
        try:
            LOGGER.info("Single image processing requested: inputId=%s", input_id)
            settings = ProcessingSettings.from_dict(settings_value)
            entry = self.registry.get(input_id, "file")
            LOGGER.debug("Single image settings validated: source=%s settings=%s", entry.path, settings.to_dict())
            self.temporary.clean()
            self.results.clear()
            image, image_format, metadata, output, regions = self.render(entry.path, settings)
            base = {"inputId": input_id, "filename": entry.path.name, "width": image.width,
                    "height": image.height, "format": image_format, "detectionCount": regions,
                    "usedModels": list(settings.model_filenames), "settingsSnapshot": settings.to_dict()}
            if regions == 0:
                LOGGER.info("Single image processing completed without detection: source=%s", entry.path)
                self.results[input_id] = {**base, "status": "undetected", "source": entry.path}
                return {**base, "status": "undetected"}
            preview = self.temporary.preview_path(entry.path.suffix)
            self.images.save(output, preview, image_format, metadata)
            token = input_id
            self.results[input_id] = {**base, "status": "processed", "source": entry.path, "preview": preview}
            LOGGER.info("Single image preview created: source=%s preview=%s regions=%d", entry.path, preview, regions)
            return {**base, "status": "processed", "previewUrl": f"/api/image-processing/preview/{token}"}
        finally:
            self.coordinator.lock.release()

    def render(self, source: Path, settings: ProcessingSettings):
        """Render one trusted source for single or sequential directory processing."""

        started_at = time.perf_counter()
        LOGGER.debug("Render started: source=%s models=%s", source, settings.model_filenames)
        model_paths = self.discovery.validate_selection(settings.model_selections)
        image, image_format = self.images.load(source)
        try:
            metadata = self.metadata.read(image)
        except Exception as error:
            raise ProcessingError("METADATA_READ_FAILED", "メタデータの読み込みに失敗しました。", "metadata_reading") from error
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, "white")
        rgb = np.asarray(Image.alpha_composite(background, rgba).convert("RGB"))
        raw_masks, _ = self.models.infer(model_paths, rgb, settings.confidence_threshold)
        try:
            alpha, regions = self.masks.process(
                raw_masks, image.width, image.height,
                settings.minimum_detection_area_percent,
                settings.mask_buffer_percent,
                settings.feather_percent,
            )
        except Exception as error:
            raise ProcessingError("MASK_PROCESSING_FAILED", "検出マスクの処理に失敗しました。", "mask_processing") from error
        try:
            output = self.mosaic.apply(image, alpha, settings.mosaic_block_percent) if regions else None
        except Exception as error:
            raise ProcessingError("IMAGE_PROCESSING_FAILED", "モザイク処理に失敗しました。", "image_processing") from error
        LOGGER.debug("Render completed: source=%s regions=%d elapsedMilliseconds=%d",
                     source, regions, round((time.perf_counter() - started_at) * 1000))
        return image, image_format, metadata, output, regions

    def discard_single_result(self) -> None:
        """Discard the previous single-image state when a new directory is accepted."""

        if not self.coordinator.lock.acquire(False):
            raise ProcessingInProgressError()
        try:
            self.temporary.clean()
            self.results.clear()
            LOGGER.debug("Previous single-image state discarded")
        finally:
            self.coordinator.lock.release()

    def save_single(self, input_id: str) -> dict:
        """Copy the current processed preview to its protected Censored path."""

        if not self.coordinator.lock.acquire(False): raise ProcessingInProgressError()
        try:
            result = self.results.get(input_id)
            if not result or result.get("status") != "processed" or not result["preview"].is_file():
                raise ProcessingError("INVALID_INPUT_REFERENCE", "保存可能な処理結果がありません。")
            output = self.images.output_path(result["source"])
            self.images.copy_preview(result["preview"], output)
            LOGGER.info("Single image saved: source=%s output=%s", result["source"], output)
            return {"status": "saved", "filename": output.name, "outputPath": str(output),
                    "detectionCount": result["detectionCount"], "usedModels": result["usedModels"]}
        finally:
            self.coordinator.lock.release()

    def preview_path(self, token: str) -> Path:
        """Resolve a preview token without accepting arbitrary paths."""

        result = self.results.get(token)
        if not result or "preview" not in result: raise ProcessingError("INVALID_INPUT_REFERENCE", "プレビューがありません。")
        return result["preview"]
