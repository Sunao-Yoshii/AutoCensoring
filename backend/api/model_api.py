"""Available segmentation model API."""

from flask import Blueprint, current_app, jsonify

model_api = Blueprint("model_api", __name__, url_prefix="/api")


@model_api.get("/models")
def get_models():
    """Return currently valid segmentation models."""

    return jsonify(models=current_app.extensions["model_discovery_service"].list_models())
