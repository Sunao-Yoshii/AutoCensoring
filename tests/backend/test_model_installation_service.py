"""Tests for background Hugging Face model setup."""

import json
import time
from pathlib import Path

from backend.application.model_installation_service import ModelInstallationService
from backend.domain.model_artifact_definition import RemoteArtifact, RepositorySnapshot, ValidatedModel
from backend.domain.model_installation_error import ModelInstallationError
from backend.domain.model_repository_definition import MODEL_REPOSITORIES
from backend.infrastructure.application_paths import ApplicationPaths


class FakeClient:
    def __init__(self, root: Path, fail_on_download_number=None):
        self.root = root
        self.fail_on_download_number = fail_on_download_number
        self.failed = False
        self.inspections = []
        self.downloads = []

    def inspect(self, definition):
        self.inspections.append(definition.repository_id)
        filename = ("erax_nsfw_yolo11m.pt" if definition.selected_by_default
                    else f"{definition.directory_name}.pt")
        source = self.root / filename
        source.write_bytes((definition.repository_id + filename).encode())
        return RepositorySnapshot(definition.repository_id, f"revision-{len(self.inspections)}",
                                  definition.license,
                                  (RemoteArtifact(filename, source.stat().st_size),))

    def download(self, repository_id, artifact, revision):
        self.downloads.append((repository_id, artifact.relative_path, revision))
        if (not self.failed and self.fail_on_download_number == len(self.downloads)):
            self.failed = True
            raise ModelInstallationError("MODEL_DOWNLOAD_FAILED", "download failed")
        return self.root / artifact.relative_path


class FakeValidator:
    def validate(self, path, relative_path, definition):
        del path
        classes = tuple(enumerate(definition.required_classes or ("class-a", "class-b")))
        task = "detect" if definition.selected_by_default else "segment"
        return ValidatedModel(relative_path, task, classes)


def wait_for(service, job_id, terminal=("completed", "failed")):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        value = service.get_job(job_id)
        if value["status"] in terminal:
            return value
        time.sleep(0.01)
    raise AssertionError("job did not finish")


def test_setup_installs_repository_directories_and_version3_manifest(tmp_path: Path) -> None:
    client = FakeClient(tmp_path)
    service = ModelInstallationService(ApplicationPaths(tmp_path), client, FakeValidator())

    started = service.start()
    result = wait_for(service, started["jobId"])

    assert result["status"] == "completed"
    assert result["repositoryCount"] == 3
    assert [item[2] for item in client.downloads] == ["revision-1", "revision-2", "revision-3"]
    for definition in MODEL_REPOSITORIES:
        assert (tmp_path / "data" / "lib" / definition.directory_name).is_dir()
    manifest = json.loads((tmp_path / "data" / "model_install.json").read_text("utf-8"))
    assert manifest["schemaVersion"] == 3
    assert manifest["installed"] is True
    assert len(manifest["repositories"]) == 3
    erax = manifest["repositories"][2]["models"][0]
    assert erax["task"] == "detect"
    assert {item["name"] for item in erax["classes"]} == {
        "anus", "make_love", "nipple", "penis", "vagina"
    }
    assert all(item["selectedByDefault"] for item in erax["classes"])
    assert service.get_status()["installed"] is True


def test_old_manifest_requires_setup_and_flat_models_are_migrated(tmp_path: Path) -> None:
    lib = tmp_path / "data" / "lib"
    lib.mkdir(parents=True)
    old = lib / "old-model.pt"
    old.write_bytes(b"legacy")
    (tmp_path / "data" / "model_install.json").write_text(
        json.dumps({"schemaVersion": 1, "installed": True, "package": "old.zip"}), encoding="utf-8")
    service = ModelInstallationService(ApplicationPaths(tmp_path), FakeClient(tmp_path), FakeValidator())

    assert service.get_status()["installed"] is False
    result = wait_for(service, service.start()["jobId"])

    assert result["status"] == "completed"
    assert (lib / "legacy" / old.name).read_bytes() == b"legacy"


def test_failed_download_can_retry_with_same_resolved_revisions(tmp_path: Path) -> None:
    client = FakeClient(tmp_path, fail_on_download_number=2)
    service = ModelInstallationService(ApplicationPaths(tmp_path), client, FakeValidator())
    job_id = service.start()["jobId"]

    assert wait_for(service, job_id)["error"]["code"] == "MODEL_DOWNLOAD_FAILED"
    assert wait_for(service, service.retry(job_id)["jobId"])["status"] == "completed"
    assert len(client.inspections) == 3
    assert [item[0] for item in client.downloads].count(MODEL_REPOSITORIES[0].repository_id) == 1
    assert client.downloads[1][2] == client.downloads[2][2]


def test_manifest_size_mismatch_marks_installation_incomplete(tmp_path: Path) -> None:
    service = ModelInstallationService(ApplicationPaths(tmp_path), FakeClient(tmp_path), FakeValidator())
    wait_for(service, service.start()["jobId"])
    manifest = json.loads((tmp_path / "data" / "model_install.json").read_text("utf-8"))
    model_path = tmp_path / "data" / manifest["repositories"][0]["models"][0]["localPath"]
    model_path.write_bytes(b"changed")

    status = service.get_status()

    assert status["installed"] is False
    assert MODEL_REPOSITORIES[0].repository_id in status["missingRepositories"]


def test_same_size_tampering_is_detected_by_sha256(tmp_path: Path) -> None:
    service = ModelInstallationService(ApplicationPaths(tmp_path), FakeClient(tmp_path), FakeValidator())
    wait_for(service, service.start()["jobId"])
    manifest = json.loads((tmp_path / "data" / "model_install.json").read_text("utf-8"))
    model_path = tmp_path / "data" / manifest["repositories"][0]["models"][0]["localPath"]
    model_path.write_bytes(b"x" * model_path.stat().st_size)

    assert service.get_status()["installed"] is False
