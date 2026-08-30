"""Application health endpoint."""

from flask import Blueprint, current_app, jsonify

from backend.application.application_state import ApplicationState

health_api = Blueprint("health_api", __name__, url_prefix="/api")


@health_api.get("/health")
def get_health():
    """Return the local backend's current health and identity."""

    state: ApplicationState = current_app.extensions["application_state"]
    return jsonify(
        status="ok",
        application=state.application_name,
        version=state.version,
    )
