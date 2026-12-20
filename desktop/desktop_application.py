"""Desktop application startup orchestration."""

from concurrent.futures import Future
import logging
import os
from threading import Thread
import time
import json
from pathlib import Path

import webview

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
# Allow for an in-flight settings PUT and the final PUT (10 seconds each).
SETTINGS_CLOSE_TIMEOUT_SECONDS = 22.0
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
            self._bind_settings_close(window)
            debug_enabled = os.environ.get(
                WEBVIEW_DEBUG_ENVIRONMENT_VARIABLE,
                "false",
            ).lower() in {"1", "true", "yes", "on"}
            if debug_enabled:
                LOGGER.warning("pywebview debug mode is enabled for frontend diagnostics")
                webview.settings["OPEN_DEVTOOLS_IN_DEBUG"] = True
            window.events.before_show += self._bind_native_drop
            webview.start(debug=debug_enabled)
        except Exception as error:
            raise WebviewStartupError("pywebview failed to start.") from error

    @staticmethod
    def _bind_settings_close(window) -> None:
        """Keep WebView2 and the local server alive until Vue finishes saving."""

        closing = False
        allow_close = False

        def request_save(result):
            try:
                window.evaluate_js(
                    "Promise.resolve(window.autocensoringFlushSettings?.() ?? true)",
                    callback=result.set_result,
                )
            except Exception as error:
                if not result.done():
                    result.set_exception(error)

        def finish_close():
            nonlocal closing, allow_close
            # Bound the wait even if the renderer stops answering evaluate_js.
            result = Future()
            Thread(target=request_save, args=(result,), daemon=True).start()
            try:
                saved = result.result(timeout=SETTINGS_CLOSE_TIMEOUT_SECONDS) is True
            except Exception:
                LOGGER.exception("Could not confirm settings save before closing")
                saved = False
            try:
                if not saved and not window.create_confirmation_dialog(
                    APP_TITLE, "設定の保存を確認できませんでした。保存せずに終了しますか？"
                ):
                    return
                allow_close = True
                window.destroy()
            except Exception:
                allow_close = False
                LOGGER.exception("Could not close the application")
            finally:
                closing = False

        def on_closing():
            nonlocal closing
            if allow_close or not window.events.loaded.is_set():
                return True
            # The native closing handler runs on the UI thread. Blocking it here
            # would also block WebView2's JavaScript callbacks.
            if not closing:
                closing = True
                Thread(target=finish_close, daemon=True).start()
            return False

        window.events.closing += on_closing

    def _shutdown(self) -> None:
        try:
            from backend.infrastructure.application_paths import ApplicationPaths
            from backend.infrastructure.temporary_file_repository import TemporaryFileRepository
            TemporaryFileRepository(ApplicationPaths.for_runtime()).clean()
        except Exception:
            LOGGER.exception("Temporary file cleanup failed during shutdown")
        LOGGER.info("Application stopped")

    def _bind_native_drop(self, window) -> None:
        """Subscribe once to the WinForms WebView2 control, across page reloads."""

        def on_message(_sender, args):
            # WebView2 supplies the path via a native file object. Never accept
            # an absolute path from JavaScript or match a cached path by basename.
            if args.WebMessageAsJson != '"FilesDropped"' or args.Source != self._server.base_url + "/":
                return
            try:
                files = list(args.AdditionalObjects or [])
                paths = [item.Path for item in files]
            except Exception:
                LOGGER.exception("Could not read the WebView2 drop")
                paths = []
            LOGGER.info("Native drop received: items=%d", len(paths))
            # WebView2 needs its UI thread to deliver evaluate_js results.
            Thread(target=self._notify_drop, args=(window, paths), daemon=True).start()

        window.native.webview.WebMessageReceived += on_message
        LOGGER.info("WebView2 file drop handler registered")

    def _drop_payload(self, paths: list[str]) -> dict:
        if not paths:
            return {"error": "ファイルの場所を取得できませんでした。もう一度ドロップしてください。"}
        if len(paths) != 1:
            return {"error": "画像またはフォルダを1件だけドロップしてください。"}
        if not paths[0] or not Path(paths[0]).is_absolute():
            return {"error": "ドロップしたファイルの場所を取得できませんでした。"}
        path = Path(paths[0])
        if path.is_file() and path.suffix.lower() not in SUPPORTED_SUFFIXES:
            return {"error": "未対応の画像形式です。", "filename": path.name}
        entry = self._native_paths.register(paths[0])
        LOGGER.info("Native input registered: inputId=%s type=%s", entry.input_id, entry.input_type)
        return {"inputId": entry.input_id, "type": entry.input_type,
                "path": str(entry.path), "filename": entry.path.name}

    def _notify_drop(self, window, paths: list[str]) -> None:
        try:
            payload = self._drop_payload(paths)
        except Exception:
            LOGGER.exception("Native drop registration failed")
            payload = {"error": "ドロップされた入力を使用できません。"}
        try:
            window.evaluate_js(
                "window.dispatchEvent(new CustomEvent('autocensoring-native-drop', {detail: "
                + json.dumps(payload, ensure_ascii=True) + "}))"
            )
        except Exception:
            LOGGER.exception("Native drop notification failed")
