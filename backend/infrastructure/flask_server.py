"""Waitress-backed local Flask server."""

import logging
import socket
import threading
from typing import Any

import requests
from waitress import create_server

from backend.app import create_app
from backend.infrastructure.native_path_registry import NativePathRegistry

LOGGER = logging.getLogger(__name__)
HOST = "127.0.0.1"
MAX_START_ATTEMPTS = 3


class FlaskServer:
    """Create and run a Waitress server bound only to a dynamic local port."""

    def __init__(self, native_path_registry: NativePathRegistry | None = None) -> None:
        self._port: int | None = None
        self._thread: threading.Thread | None = None
        self._server: Any | None = None
        self.native_path_registry = native_path_registry or NativePathRegistry()

    @property
    def base_url(self) -> str:
        """Return the server base URL after a successful start."""

        if self._port is None:
            raise RuntimeError("Flask server has not been started.")
        return f"http://{HOST}:{self._port}"

    def start(self) -> None:
        """Bind Waitress to a dynamic port and run it in a daemon thread."""

        if self._thread is not None:
            raise RuntimeError("Flask server is already running.")

        last_error: OSError | None = None
        for attempt in range(1, MAX_START_ATTEMPTS + 1):
            port = self._find_available_port()
            try:
                server = create_server(create_app(self.native_path_registry), host=HOST, port=port)
            except OSError as error:
                last_error = error
                LOGGER.warning(
                    "Backend bind attempt %d/%d failed on port %d",
                    attempt,
                    MAX_START_ATTEMPTS,
                    port,
                    exc_info=True,
                )
                continue

            self._port = port
            self._server = server
            self._thread = threading.Thread(
                target=server.run,
                name="FlaskServer",
                daemon=True,
            )
            self._thread.start()
            LOGGER.info("Backend server starting at %s", self.base_url)
            return

        raise RuntimeError(
            f"Could not start the backend after {MAX_START_ATTEMPTS} attempts."
        ) from last_error

    def is_ready(self) -> bool:
        """Return whether the health API is accepting local requests."""

        if self._thread is None or not self._thread.is_alive():
            return False
        try:
            response = requests.get(f"{self.base_url}/api/health", timeout=0.5)
            return response.status_code == 200 and response.json().get("status") == "ok"
        except requests.RequestException:
            return False

    @staticmethod
    def _find_available_port() -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind((HOST, 0))
            return int(sock.getsockname()[1])
