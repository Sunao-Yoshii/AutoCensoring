"""AutoCensoring production-style desktop entry point."""

import logging
import logging.handlers
import os
import sys

from backend.infrastructure.application_paths import ApplicationPaths
from desktop.desktop_application import (
    BackendStartupError,
    DesktopApplication,
    WebviewStartupError,
)

LOG_FORMAT = "%(asctime)s [%(levelname)s] [%(threadName)s] %(name)s - %(message)s"


def _configure_logging() -> None:
    log_directory = ApplicationPaths.for_runtime().application_root / "logs"
    log_directory.mkdir(parents=True, exist_ok=True)
    level_name = os.environ.get("AUTOCENSORING_LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)

    file_handler = logging.handlers.RotatingFileHandler(
        log_directory / "application.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    console_handler = logging.StreamHandler()
    logging.basicConfig(
        level=level,
        format=LOG_FORMAT,
        handlers=[file_handler, console_handler],
        force=True,
    )


def _run_self_test() -> int:
    """Verify the frozen runtime and its bundled application resources."""

    logger = logging.getLogger(__name__)
    try:
        # These imports make missing Python modules or native DLLs fail before
        # a release is handed to a Python-free target machine.
        import cv2  # noqa: F401
        import onnxruntime  # noqa: F401
        import torch  # noqa: F401
        import ultralytics  # noqa: F401
        import webview  # noqa: F401

        from backend.app import create_app

        application = create_app()
        with application.test_client() as client:
            health_response = client.get("/api/health")
            index_response = client.get("/")
        if health_response.status_code != 200 or index_response.status_code != 200:
            logger.error(
                "Self-test HTTP checks failed: health=%s index=%s",
                health_response.status_code,
                index_response.status_code,
            )
            return 1
        logger.info(
            "Self-test passed: frozen=%s root=%s",
            bool(getattr(sys, "frozen", False)),
            ApplicationPaths.for_runtime().application_root,
        )
        return 0
    except Exception:
        logger.exception("Self-test failed")
        return 1


def main() -> int:
    """Start AutoCensoring and return a documented process exit code."""

    _configure_logging()
    if "--self-test" in sys.argv[1:]:
        return _run_self_test()
    logger = logging.getLogger(__name__)
    try:
        DesktopApplication().run()
        return 0
    except BackendStartupError:
        logger.exception("Flask server startup failed")
        return 2
    except WebviewStartupError:
        logger.exception("pywebview startup failed")
        return 3
    except Exception:
        logger.exception("Application startup failed")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
