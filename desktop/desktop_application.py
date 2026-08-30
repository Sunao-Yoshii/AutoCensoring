"""Desktop application startup orchestration."""

import logging
import os
import time
import json
from pathlib import Path

import webview
from webview.dom import DOMEventHandler

from backend.infrastructure.flask_server import FlaskServer
from desktop.desktop_api import DesktopApi
from backend.infrastructure.native_path_registry import NativePathRegistry
from backend.infrastructure.image_repository import SUPPORTED_SUFFIXES
from desktop.window_config import (
    APP_TITLE,
    WINDOW_BACKGROUND_COLOR,
    WINDOW_CONFIRM_CLOSE,
    WINDOW_FULLSCREEN,
    WINDOW_HEIGHT,
    WINDOW_MIN_HEIGHT,
    WINDOW_MIN_WIDTH,
    WINDOW_ON_TOP,
    WINDOW_RESIZABLE,
    WINDOW_WIDTH,
)

LOGGER = logging.getLogger(__name__)
BACKEND_TIMEOUT_SECONDS = 10.0
BACKEND_POLL_INTERVAL_SECONDS = 0.1
WEBVIEW_DEBUG_ENVIRONMENT_VARIABLE = "AUTOCENSORING_WEBVIEW_DEBUG"


class BackendStartupError(RuntimeError):
    """Indicate that the local Flask backend could not become ready."""


class WebviewStartupError(RuntimeError):
    """Indicate that the native pywebview window could not start."""


class DesktopApplication:
    """Coordinate backend startup, readiness, and the native window lifecycle."""

    def __init__(self, server: FlaskServer | None = None) -> None:
        self._native_paths = NativePathRegistry()
        self._server = server or FlaskServer(self._native_paths)
        if server is not None:
            self._native_paths = getattr(server, "native_path_registry", self._native_paths)

    def run(self) -> None:
        """Run the complete desktop application lifecycle."""

        LOGGER.info("Application started")
        try:
            from backend.infrastructure.application_paths import ApplicationPaths
            from backend.infrastructure.temporary_file_repository import TemporaryFileRepository
            TemporaryFileRepository(ApplicationPaths.for_runtime()).clean()
            self._start_backend()
            self._wait_for_backend()
            self._create_window()
        finally:
            self._shutdown()

    def _start_backend(self) -> None:
        try:
            self._server.start()
        except Exception as error:
            raise BackendStartupError("Flask server failed to start.") from error

    def _wait_for_backend(self) -> None:
        deadline = time.monotonic() + BACKEND_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            if self._server.is_ready():
                LOGGER.info("Backend server is ready at %s", self._server.base_url)
                return
            time.sleep(BACKEND_POLL_INTERVAL_SECONDS)
        raise BackendStartupError("Flask server did not become ready within 10 seconds.")

    def _create_window(self) -> None:
        try:
            window = webview.create_window(
                APP_TITLE,
                self._server.base_url,
                width=WINDOW_WIDTH,
                height=WINDOW_HEIGHT,
                min_size=(WINDOW_MIN_WIDTH, WINDOW_MIN_HEIGHT),
                resizable=WINDOW_RESIZABLE,
                fullscreen=WINDOW_FULLSCREEN,
                on_top=WINDOW_ON_TOP,
                confirm_close=WINDOW_CONFIRM_CLOSE,
                background_color=WINDOW_BACKGROUND_COLOR,
                js_api=DesktopApi(),
            )
            debug_enabled = os.environ.get(
                WEBVIEW_DEBUG_ENVIRONMENT_VARIABLE,
                "false",
            ).lower() in {"1", "true", "yes", "on"}
            if debug_enabled:
                LOGGER.warning("pywebview debug mode is enabled for frontend diagnostics")
                webview.settings["OPEN_DEVTOOLS_IN_DEBUG"] = True
            webview.start(self._bind_native_drop, window, debug=debug_enabled)
        except Exception as error:
            raise WebviewStartupError("pywebview failed to start.") from error

    def _shutdown(self) -> None:
        try:
            from backend.infrastructure.application_paths import ApplicationPaths
            from backend.infrastructure.temporary_file_repository import TemporaryFileRepository
            TemporaryFileRepository(ApplicationPaths.for_runtime()).clean()
        except Exception:
            LOGGER.exception("Temporary file cleanup failed during shutdown")
        LOGGER.info("Application stopped")

    def _bind_native_drop(self, window) -> None:
        """Register the Python-side DOM drop handler that owns absolute paths."""

        def on_drop(event):
            files = event.get("dataTransfer", event.get("domTransfer", {})).get("files", [])
            paths = [item.get("pywebviewFullPath") for item in files if item.get("pywebviewFullPath")]
            if len(paths) != 1:
                payload = {"error": "画像またはフォルダを1件だけドロップしてください。"}
            else:
                try:
                    dropped_path = Path(paths[0])
                    if dropped_path.is_file() and dropped_path.suffix.lower() not in SUPPORTED_SUFFIXES:
                        payload = {"error": "未対応の画像形式です。", "filename": dropped_path.name}
                    else:
                        entry = self._native_paths.register(paths[0])
                        payload = {"inputId": entry.input_id, "type": entry.input_type,
                                   "path": str(entry.path), "filename": entry.path.name}
                except Exception:
                    LOGGER.exception("Native drop registration failed")
                    payload = {"error": "ドロップされた入力を使用できません。"}
            window.evaluate_js(
                "window.dispatchEvent(new CustomEvent('autocensoring-native-drop', {detail: "
                + json.dumps(payload, ensure_ascii=True) + "}))"
            )
        window.dom.document.events.drop += DOMEventHandler(on_drop, True, True)
