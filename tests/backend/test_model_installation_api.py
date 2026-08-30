"""API contract tests for background model setup."""

from unittest.mock import Mock

import pytest

from backend.app import create_app
from backend.domain.model_installation_error import ModelInstallationInProgressError


@pytest.fixture()
def client():
    app = create_app()
    service = Mock()
    service.get_status.return_value = {"installed": False, "schemaVersion": 3,
                                       "requiredRepositories": ["repo"],
                                       "missingRepositories": ["repo"]}
    service.start.return_value = {"jobId": "job-1", "status": "started"}
    service.get_job.return_value = {"jobId": "job-1", "status": "running", "phase": "downloading"}
    service.retry.return_value = {"jobId": "job-1", "status": "started"}
    app.extensions["model_installation_service"] = service
    return app.test_client()


def test_status_and_job_endpoints(client) -> None:
    assert client.get("/api/model-installation/status").json["schemaVersion"] == 3
    assert client.post("/api/model-installation/start").json == {"jobId": "job-1", "status": "started"}
    assert client.get("/api/model-installation/jobs/job-1").json["phase"] == "downloading"
    assert client.post("/api/model-installation/jobs/job-1/retry").json["status"] == "started"


def test_concurrent_setup_returns_conflict(client) -> None:
    client.application.extensions["model_installation_service"].start.side_effect = ModelInstallationInProgressError()

    response = client.post("/api/model-installation/start")

    assert response.status_code == 409
    assert response.json["error"]["code"] == "MODEL_INSTALLATION_IN_PROGRESS"
