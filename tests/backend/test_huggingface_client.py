"""Hugging Face metadata selection and model validation tests."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.application.model_validation_service import ModelValidationService
from backend.domain.model_installation_error import ModelInstallationError
from backend.domain.model_repository_definition import MODEL_REPOSITORIES
from backend.infrastructure.huggingface_client import HuggingFaceClient


def sibling(name, size=10, sha="a" * 64):
    return SimpleNamespace(rfilename=name, size=size,
                           lfs=SimpleNamespace(size=size, sha256=sha))


class FakeApi:
    def __init__(self, siblings):
        self.siblings = siblings
        self.calls = []

    def model_info(self, repository_id, **kwargs):
        self.calls.append((repository_id, kwargs))
        return SimpleNamespace(sha="commit-sha", siblings=self.siblings,
                               card_data=SimpleNamespace(license="test-license"))


def test_dynamic_selection_excludes_training_samples_and_keeps_matching_configs() -> None:
    api = FakeApi([
        sibling("model.pt"), sibling("model.onnx"), sibling("config.yaml"),
        sibling("other/config.json"), sibling("training/best.pt"),
        sibling("runs/result.pt"), sibling("last.pt"), sibling("sample.pt"),
        sibling("README.md"), sibling("preview.png"),
    ])
    client = HuggingFaceClient(api, lambda **kwargs: "unused")

    snapshot = client.inspect(MODEL_REPOSITORIES[1])

    assert snapshot.revision == "commit-sha"
    assert snapshot.license == "test-license"
    assert [item.relative_path for item in snapshot.artifacts] == [
        "model.pt", "model.onnx", "config.yaml"
    ]
    assert api.calls[0][1]["files_metadata"] is True


def test_erax_selection_downloads_only_the_fixed_medium_file(tmp_path: Path) -> None:
    api = FakeApi([sibling("erax_nsfw_yolo11n.pt"),
                   sibling("erax_nsfw_yolo11m.pt"), sibling("model.onnx")])
    calls = []
    client = HuggingFaceClient(api, lambda **kwargs: calls.append(kwargs) or str(tmp_path / "model"))

    snapshot = client.inspect(MODEL_REPOSITORIES[2])
    client.download(snapshot.repository_id, snapshot.artifacts[0], snapshot.revision)

    assert [item.relative_path for item in snapshot.artifacts] == ["erax_nsfw_yolo11m.pt"]
    assert calls[0]["revision"] == "commit-sha"


def test_repository_without_model_candidate_is_rejected() -> None:
    client = HuggingFaceClient(FakeApi([sibling("README.md")]), lambda **kwargs: "unused")

    with pytest.raises(ModelInstallationError) as caught:
        client.inspect(MODEL_REPOSITORIES[0])

    assert caught.value.code == "MODEL_ARTIFACT_NOT_FOUND"


def test_model_validation_accepts_detect_and_requires_erax_classes(tmp_path: Path) -> None:
    path = tmp_path / "model.pt"
    path.write_bytes(b"model")
    validator = ModelValidationService(
        lambda value: SimpleNamespace(task="detect", names={
            7: "anus", 9: "make_love", 12: "nipple", 20: "penis", 30: "vagina"
        }))

    result = validator.validate(path, path.name, MODEL_REPOSITORIES[2])

    assert result.task == "detect"
    assert result.classes[0] == (7, "anus")


def test_model_validation_rejects_missing_required_class(tmp_path: Path) -> None:
    path = tmp_path / "model.pt"
    path.write_bytes(b"model")
    validator = ModelValidationService(
        lambda value: SimpleNamespace(task="detect", names={0: "anus"}))

    with pytest.raises(ModelInstallationError) as caught:
        validator.validate(path, path.name, MODEL_REPOSITORIES[2])

    assert caught.value.code == "MODEL_CLASS_MISSING"
