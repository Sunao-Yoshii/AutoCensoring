"""Background Hugging Face model setup API."""

from flask import Blueprint, current_app, jsonify

from backend.domain.model_installation_error import ModelInstallationError

model_installation_api = Blueprint("model_installation_api", __name__,
                                   url_prefix="/api/model-installation")


def _service():
    return current_app.extensions["model_installation_service"]


def _error(error: ModelInstallationError):
    status = 409 if error.code == "MODEL_INSTALLATION_IN_PROGRESS" else 400
    return jsonify(error={"code": error.code, "message": str(error), **error.details}), status


@model_installation_api.get("/status")
def get_status():
    return jsonify(_service().get_status())


@model_installation_api.post("/start")
def start():
    try:
        return jsonify(_service().start())
    except ModelInstallationError as error:
        return _error(error)


@model_installation_api.get("/jobs/<job_id>")
def get_job(job_id):
    try:
        return jsonify(_service().get_job(job_id))
    except ModelInstallationError as error:
        return _error(error)


@model_installation_api.post("/jobs/<job_id>/retry")
def retry(job_id):
    try:
        return jsonify(_service().retry(job_id))
    except ModelInstallationError as error:
        return _error(error)
