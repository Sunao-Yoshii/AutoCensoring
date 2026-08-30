"""Atomic JSON persistence for user-configurable application settings."""

import json
import logging
import os
import threading
from pathlib import Path

from backend.infrastructure.application_paths import ApplicationPaths

LOGGER = logging.getLogger(__name__)


class ApplicationSettingsRepository:
    """Read and atomically replace the settings document."""

    def __init__(self, paths: ApplicationPaths | None = None) -> None:
        self._path = (paths or ApplicationPaths.for_runtime()).application_settings_path
        self._lock = threading.Lock()

    def read(self) -> dict | None:
        """Return the settings document, or None when absent or unreadable."""

        with self._lock:
            if not self._path.is_file():
                return None
            try:
                value = json.loads(self._path.read_text(encoding="utf-8"))
                if not isinstance(value, dict):
                    raise ValueError("settings root must be an object")
                return value
            except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
                LOGGER.warning(
                    "Application settings could not be read; defaults will be used: path=%s",
                    self._path,
                    exc_info=True,
                )
                return None

    def write(self, value: dict) -> None:
        """Atomically replace the settings document with UTF-8 JSON."""

        serialized = json.dumps(
            value,
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n"
        temporary_path = self._path.with_suffix(self._path.suffix + ".tmp")
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            try:
                temporary_path.write_text(serialized, encoding="utf-8")
                os.replace(temporary_path, self._path)
            finally:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError:
                    LOGGER.warning(
                        "Temporary settings file could not be removed: path=%s",
                        temporary_path,
                        exc_info=True,
                    )
