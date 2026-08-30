"""Flask application factory and development entry point."""

import logging
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from backend.api.health_api import health_api
from backend.api.application_settings_api import application_settings_api
from backend.api.model_installation_api import model_installation_api
from backend.api.model_api import model_api
from backend.api.image_processing_api import image_processing_api
from backend.application.directory_processing_service import DirectoryProcessingService
from backend.application.image_processing_service import ImageProcessingService, ProcessingCoordinator
from backend.application.model_discovery_service import ModelDiscoveryService
from backend.application.processing_job_service import ProcessingJobService
from backend.application.application_state import ApplicationState
from backend.application.application_settings_service import ApplicationSettingsService
from backend.application.model_installation_service import ModelInstallationService
from backend.infrastructure.application_paths import ApplicationPaths
from backend.infrastructure.native_path_registry import NativePathRegistry

LOGGER = logging.getLogger(__name__)
STATIC_DIRECTORY = Path(__file__).resolve().parent / "static"


def create_app(native_path_registry: NativePathRegistry | None = None) -> Flask:
    """Create and configure the AutoCensoring Flask application."""

    index_file = STATIC_DIRECTORY / "index.html"
    if not index_file.is_file():
        raise FileNotFoundError(
            "Frontend build files were not found. Run npm run build before "
            "starting the application."
        )

    app = Flask(
        __name__,
        static_folder=str(STATIC_DIRECTORY),
        static_url_path="/",
    )
    app.json.ensure_ascii = False
    app.config.update(
        DEBUG=False,
        PROPAGATE_EXCEPTIONS=False,
    )

    app.extensions["application_state"] = ApplicationState()
    app.extensions["model_installation_service"] = ModelInstallationService()
    paths = ApplicationPaths.for_runtime()
    registry = native_path_registry or NativePathRegistry()
    discovery = ModelDiscoveryService(paths)
    settings_service = ApplicationSettingsService(discovery)
    coordinator = ProcessingCoordinator()
    image_service = ImageProcessingService(registry, paths, discovery=discovery, coordinator=coordinator)
    directory_service = DirectoryProcessingService(registry, image_service)
    app.extensions.update(native_path_registry=registry, model_discovery_service=discovery,
                          application_settings_service=settings_service,
                          image_processing_service=image_service, directory_processing_service=directory_service,
                          processing_job_service=ProcessingJobService(directory_service, coordinator))
    app.register_blueprint(health_api)
    app.register_blueprint(application_settings_api)
    app.register_blueprint(model_installation_api)
    app.register_blueprint(model_api)
    app.register_blueprint(image_processing_api)

    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>")
    def serve_spa(path: str):
        if path == "api" or path.startswith("api/"):
            abort(404)
        requested_file = STATIC_DIRECTORY / path
        if path and requested_file.is_file():
            return send_from_directory(STATIC_DIRECTORY, path)
        return send_from_directory(STATIC_DIRECTORY, "index.html")

    @app.errorhandler(404)
    def handle_not_found(error: HTTPException):
        del error
        if not (request.path == "/api" or request.path.startswith("/api/")):
            return send_from_directory(STATIC_DIRECTORY, "index.html")
        return jsonify(
            error={
                "code": "API_NOT_FOUND",
                "message": "指定されたAPIは存在しません。",
            }
        ), 404

    @app.errorhandler(Exception)
    def handle_internal_error(error: Exception):
        if isinstance(error, HTTPException):
            return error
        LOGGER.exception("Unhandled API exception", exc_info=error)
        return jsonify(
            error={
                "code": "INTERNAL_SERVER_ERROR",
                "message": "内部エラーが発生しました。",
            }
        ), 500

    return app


def run_development_server() -> None:
    """Run a fixed-port backend for the Vite development proxy."""

    from waitress import serve

    serve(create_app(), host="127.0.0.1", port=5000)


if __name__ == "__main__":
    run_development_server()
