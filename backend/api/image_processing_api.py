"""Image processing, preview, saving, and directory job APIs."""

import logging

from flask import Blueprint, current_app, jsonify, request, send_file

from backend.domain.processing_error import ProcessingError, ProcessingInProgressError

image_processing_api = Blueprint("image_processing_api", __name__, url_prefix="/api/image-processing")
LOGGER = logging.getLogger(__name__)


def _payload():
    value = request.get_json(silent=True)
    if not isinstance(value, dict): raise ProcessingError("INVALID_PROCESSING_SETTINGS", "リクエストが正しくありません。")
    return value


def _error(error):
    LOGGER.warning("Image processing request failed: code=%s stage=%s", error.code, error.stage,
                   exc_info=True)
    status = 409 if isinstance(error, ProcessingInProgressError) else 400
    payload = {"error": {"code": error.code, "message": str(error)}}
    if error.details: payload["error"]["details"] = error.details
    return jsonify(payload), status


@image_processing_api.post("/process-single")
def process_single():
    """Process one registered native image."""

    try:
        data = _payload()
        return jsonify(current_app.extensions["image_processing_service"].process_single(data.get("inputId", ""), data.get("settings", {})))
    except ProcessingError as error: return _error(error)


@image_processing_api.post("/save-single")
def save_single():
    """Save the current preview to its fixed output path."""

    try: return jsonify(current_app.extensions["image_processing_service"].save_single(_payload().get("inputId", "")))
    except ProcessingError as error: return _error(error)


@image_processing_api.get("/preview/<token>")
def preview(token):
    """Serve one server-owned temporary preview."""

    try: return send_file(current_app.extensions["image_processing_service"].preview_path(token), conditional=True)
    except ProcessingError as error: return _error(error)


@image_processing_api.get("/source/<input_id>")
def source_preview(input_id):
    """Serve one registered source image without accepting a path."""

    try: return send_file(current_app.extensions["native_path_registry"].get(input_id, "file").path, conditional=True)
    except ProcessingError as error: return _error(error)


@image_processing_api.post("/inspect-directory")
def inspect_directory():
    """Inspect direct supported files before confirmation."""

    try: return jsonify(current_app.extensions["directory_processing_service"].inspect(_payload().get("inputId", "")))
    except ProcessingError as error: return _error(error)


@image_processing_api.post("/process-directory")
def process_directory():
    """Start one sequential directory job."""

    try:
        data = _payload()
        return jsonify(current_app.extensions["processing_job_service"].start(data.get("inputId", ""), data.get("settings", {})))
    except ProcessingError as error: return _error(error)


@image_processing_api.get("/jobs/<job_id>")
def get_job(job_id):
    """Return one background job snapshot."""

    try: return jsonify(current_app.extensions["processing_job_service"].get(job_id))
    except ProcessingError as error: return _error(error)
