"""Persistent application-settings API."""

import logging

from flask import Blueprint, current_app, jsonify, request

from backend.domain.processing_error import ProcessingError

application_settings_api = Blueprint("application_settings_api", __name__, url_prefix="/api/settings")
LOGGER = logging.getLogger(__name__)


@application_settings_api.get("")
def get_application_settings():
    """Return reconciled saved settings or first-run defaults."""

    return jsonify(settings=current_app.extensions["application_settings_service"].get())


@application_settings_api.put("")
def save_application_settings():
    """Validate and atomically persist a complete settings snapshot."""

    try:
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            raise ProcessingError("INVALID_APPLICATION_SETTINGS", "リクエストが正しくありません。")
        settings = current_app.extensions["application_settings_service"].save(body.get("settings"))
        return jsonify(settings=settings)
    except ProcessingError as error:
        LOGGER.warning("Application settings request rejected: code=%s", error.code)
        payload = {"error": {"code": error.code, "message": str(error)}}
        if error.details:
            payload["error"]["details"] = error.details
        return jsonify(payload), 400
