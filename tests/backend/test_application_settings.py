"""Tests for persistent processing preferences."""

import json

import pytest

from backend.app import create_app
from backend.application.application_settings_service import ApplicationSettingsService
from backend.domain.processing_error import ProcessingError
from backend.infrastructure.application_paths import ApplicationPaths
from backend.infrastructure.application_settings_repository import ApplicationSettingsRepository


class FakeDiscovery:
    def __init__(self, models=None):
        self.models = models if models is not None else [{
            "modelId": "repo/model.pt",
            "selectedByDefault": True,
            "classes": [
                {"id": 0, "name": "first", "selectedByDefault": True},
                {"id": 1, "name": "second", "selectedByDefault": False},
            ],
        }]

    def list_models(self):
        return self.models


def settings_value(models=None):
    return {
        "mosaicBlockPercent": 2.0,
        "maskBufferPercent": 1.0,
        "featherPercent": 0.2,
        "confidenceThreshold": 0.4,
        "minimumDetectionAreaPercent": 0.01,
        "models": [{"modelId": "repo/model.pt", "classIds": [1]}]
        if models is None else models,
    }


def service_for(tmp_path, discovery=None):
    paths = ApplicationPaths(tmp_path)
    repository = ApplicationSettingsRepository(paths)
    return ApplicationSettingsService(discovery or FakeDiscovery(), repository), paths


def test_first_run_uses_manifest_model_defaults(tmp_path) -> None:
    service, _ = service_for(tmp_path)

    result = service.get()

    assert result["mosaicBlockPercent"] == 1.0
    assert result["models"] == [{"modelId": "repo/model.pt", "classIds": [0]}]


def test_settings_are_saved_atomically_and_restored(tmp_path) -> None:
    service, paths = service_for(tmp_path)

    saved = service.save(settings_value())
    restored, _ = service_for(tmp_path)

    assert restored.get() == saved
    document = json.loads(paths.application_settings_path.read_text(encoding="utf-8"))
    assert document == {"schemaVersion": 1, "processingSettings": saved}
    assert not paths.application_settings_path.with_suffix(".json.tmp").exists()


def test_all_models_can_be_disabled_and_the_choice_is_restored(tmp_path) -> None:
    service, _ = service_for(tmp_path)

    service.save(settings_value(models=[]))

    assert service.get()["models"] == []


def test_removed_models_and_classes_are_discarded_without_enabling_defaults(tmp_path) -> None:
    service, _ = service_for(tmp_path)
    service.save(settings_value())
    changed_discovery = FakeDiscovery([{
        "modelId": "repo/model.pt",
        "selectedByDefault": True,
        "classes": [{"id": 0, "name": "first", "selectedByDefault": True}],
    }])
    restored, _ = service_for(tmp_path, changed_discovery)

    assert restored.get()["models"] == []


def test_corrupt_settings_fall_back_to_defaults(tmp_path) -> None:
    service, paths = service_for(tmp_path)
    paths.data_dir.mkdir(parents=True)
    paths.application_settings_path.write_text("{broken", encoding="utf-8")

    result = service.get()

    assert result["models"] == [{"modelId": "repo/model.pt", "classIds": [0]}]


def test_invalid_or_unknown_values_are_rejected(tmp_path) -> None:
    service, _ = service_for(tmp_path)

    with pytest.raises(ProcessingError) as caught:
        service.save(settings_value() | {
            "confidenceThreshold": float("nan"),
            "models": [{"modelId": "missing.pt", "classIds": [0]}],
        })

    assert caught.value.code == "INVALID_APPLICATION_SETTINGS"
    assert {item["field"] for item in caught.value.details} == {
        "confidenceThreshold", "models",
    }


def test_settings_api_returns_and_saves_snapshots(tmp_path) -> None:
    service, _ = service_for(tmp_path)
    app = create_app()
    app.config["TESTING"] = True
    app.extensions["application_settings_service"] = service
    client = app.test_client()

    assert client.get("/api/settings").json["settings"]["models"][0]["classIds"] == [0]
    response = client.put("/api/settings", json={"settings": settings_value(models=[])})

    assert response.status_code == 200
    assert response.json["settings"]["models"] == []


def test_settings_api_rejects_invalid_payload(tmp_path) -> None:
    service, _ = service_for(tmp_path)
    app = create_app()
    app.extensions["application_settings_service"] = service

    response = app.test_client().put("/api/settings", json={"settings": {}})

    assert response.status_code == 400
    assert response.json["error"]["code"] == "INVALID_APPLICATION_SETTINGS"
