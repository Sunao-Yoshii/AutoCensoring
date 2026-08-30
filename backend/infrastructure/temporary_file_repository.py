"""Lifecycle management for the single-image preview file."""

import logging
from pathlib import Path

from backend.infrastructure.application_paths import ApplicationPaths
from backend.domain.processing_error import ProcessingError

LOGGER = logging.getLogger(__name__)


class TemporaryFileRepository:
    """Create, locate, and clean the application preview directory."""

    def __init__(self, paths: ApplicationPaths) -> None:
        self.directory = paths.data_dir / "tmp"

    def clean(self) -> None:
        """Delete preview files while preserving the temporary directory."""

        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            for path in self.directory.iterdir():
                if path.is_file():
                    path.unlink()
                    LOGGER.debug("Temporary file removed: %s", path)
        except OSError as error:
            raise ProcessingError("TEMPORARY_FILE_FAILED", "一時ファイルの操作に失敗しました。") from error

    def preview_path(self, source_suffix: str) -> Path:
        """Return the fixed preview path matching the source extension."""

        suffix = ".jpg" if source_suffix.lower() in {".jpg", ".jpeg"} else source_suffix.lower()
        return self.directory / f"current_preview{suffix}"
