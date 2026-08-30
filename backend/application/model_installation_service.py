"""Background Hugging Face model setup orchestration."""

import logging
import shutil
import threading
import uuid
from datetime import datetime
from pathlib import Path

from backend.application.model_validation_service import ModelValidationService
from backend.domain.model_installation_error import (
    ModelInstallationError,
    ModelInstallationInProgressError,
)
from backend.domain.model_repository_definition import MODEL_REPOSITORIES, SCHEMA_VERSION
from backend.infrastructure.application_paths import ApplicationPaths
from backend.infrastructure.file_hash_service import calculate_sha256
from backend.infrastructure.huggingface_client import HuggingFaceClient
from backend.infrastructure.model_manifest_repository import ModelManifestRepository
from backend.infrastructure.model_staging_repository import ModelStagingRepository

LOGGER = logging.getLogger(__name__)
DISK_RESERVE_BYTES = 500 * 1024 * 1024


class ModelInstallationService:
    """Install the three required model repositories in one resumable job."""

    def __init__(self, paths: ApplicationPaths | None = None, client=None, validator=None):
        self.paths = paths or ApplicationPaths.for_runtime()
        self.client = client or HuggingFaceClient(cache_dir=self.paths.data_dir / "tmp" / "huggingface-cache")
        self.validator = validator or ModelValidationService()
        self.manifests = ModelManifestRepository(self.paths)
        self.staging = ModelStagingRepository(self.paths)
        self._installation_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._jobs: dict[str, dict] = {}
        self._contexts: dict[str, dict] = {}

    def get_status(self) -> dict:
        return self.manifests.status()

    def start(self) -> dict:
        if not self._installation_lock.acquire(False):
            raise ModelInstallationInProgressError()
        job_id = str(uuid.uuid4())
        installation_id = str(uuid.uuid4())
        state = self._initial_state(job_id)
        with self._state_lock:
            self._jobs[job_id] = state
            self._contexts[job_id] = {"installationId": installation_id, "snapshots": None,
                                      "completedRepositories": {}}
        threading.Thread(target=self._run, args=(job_id,), daemon=True,
                         name=f"ModelSetup-{job_id[:8]}").start()
        return {"jobId": job_id, "status": "started"}

    def get_job(self, job_id: str) -> dict:
        with self._state_lock:
            state = self._jobs.get(job_id)
            if state is None:
                raise ModelInstallationError("MODEL_INSTALLATION_INCOMPLETE", "セットアップジョブが見つかりません。")
            return self._copy_state(state)

    def retry(self, job_id: str) -> dict:
        with self._state_lock:
            state = self._jobs.get(job_id)
            if state is None or state.get("status") != "failed":
                raise ModelInstallationError("MODEL_INSTALLATION_INCOMPLETE", "再試行できるジョブがありません。")
        if not self._installation_lock.acquire(False):
            raise ModelInstallationInProgressError()
        with self._state_lock:
            state.update(status="running", phase="preparing", error=None,
                         currentRepository="", currentFilename="")
            for repository in state["repositories"]:
                if repository["status"] == "failed":
                    repository["status"] = "waiting"
        threading.Thread(target=self._run, args=(job_id,), daemon=True,
                         name=f"ModelRetry-{job_id[:8]}").start()
        return {"jobId": job_id, "status": "started"}

    def _run(self, job_id: str) -> None:
        try:
            self._execute(job_id)
        except ModelInstallationError as error:
            LOGGER.exception("Model setup failed: jobId=%s code=%s", job_id, error.code)
            with self._state_lock:
                state = self._jobs[job_id]
                state.update(status="failed", phase="error",
                             error={"code": error.code, "message": str(error), **error.details})
                current = state.get("currentRepository")
                for repository in state["repositories"]:
                    if repository["repositoryId"] == current:
                        repository["status"] = "failed"
        except Exception as error:
            LOGGER.exception("Unexpected model setup failure: jobId=%s", job_id)
            with self._state_lock:
                self._jobs[job_id].update(
                    status="failed", phase="error",
                    error={"code": "MODEL_INSTALLATION_INCOMPLETE",
                           "message": "モデルのインストールを完了できませんでした。"},
                )
        finally:
            self._installation_lock.release()

    def _execute(self, job_id: str) -> None:
        context = self._contexts[job_id]
        staging_root = self.staging.directory(context["installationId"])
        try:
            self.staging.migrate_legacy_models()
        except (OSError, shutil.Error) as error:
            raise ModelInstallationError("MODEL_WRITE_PERMISSION_DENIED",
                                         "旧モデルを移行できませんでした。") from error
        snapshots = context.get("snapshots")
        if snapshots is None:
            snapshots = []
            for definition in MODEL_REPOSITORIES:
                self._set_repository(job_id, definition.repository_id, "inspecting",
                                     phase="inspecting", filename="")
                LOGGER.info("Hugging Face repository inspection started: %s", definition.repository_id)
                snapshots.append(self.client.inspect(definition))
            context["snapshots"] = tuple(snapshots)
        total_bytes = sum(artifact.file_size or 0 for snapshot in snapshots
                          for artifact in snapshot.artifacts)
        total_files = sum(len(snapshot.artifacts) for snapshot in snapshots)
        required_space = total_bytes * 2 + DISK_RESERVE_BYTES
        available_space = shutil.disk_usage(self.paths.data_dir.parent).free
        if total_bytes and available_space < required_space:
            raise ModelInstallationError("INSUFFICIENT_DISK_SPACE",
                                         "モデルを保存するための空き容量が不足しています。",
                                         {"requiredBytes": required_space,
                                          "availableBytes": available_space})
        with self._state_lock:
            self._jobs[job_id].update(totalBytes=total_bytes, totalFiles=total_files)
            for repository, snapshot in zip(self._jobs[job_id]["repositories"], snapshots, strict=True):
                repository["totalBytes"] = sum(item.file_size or 0 for item in snapshot.artifacts)
                repository["totalFiles"] = len(snapshot.artifacts)

        manifest_repositories = []
        completed_bytes = completed_files = 0
        repository_completed = {}
        for definition, snapshot in zip(MODEL_REPOSITORIES, snapshots, strict=True):
            repository_dir = staging_root / definition.directory_name
            values = [artifact for artifact in snapshot.artifacts
                      if self._staged_file_valid(repository_dir, artifact)]
            repository_completed[definition.repository_id] = {
                "bytes": sum(item.file_size or 0 for item in values), "files": len(values)
            }
            completed_bytes += repository_completed[definition.repository_id]["bytes"]
            completed_files += repository_completed[definition.repository_id]["files"]
        with self._state_lock:
            self._jobs[job_id].update(completedBytes=completed_bytes, completedFiles=completed_files)
            for repository in self._jobs[job_id]["repositories"]:
                progress = repository_completed[repository["repositoryId"]]
                repository.update(completedBytes=progress["bytes"], completedFiles=progress["files"])
        for definition, snapshot in zip(MODEL_REPOSITORIES, snapshots, strict=True):
            repository_dir = staging_root / definition.directory_name
            previous = context["completedRepositories"].get(definition.repository_id)
            if previous and repository_dir.is_dir():
                manifest_repositories.append(previous)
                self._set_repository(job_id, definition.repository_id, "completed",
                                     phase="validating", filename="")
                continue
            repository_dir.mkdir(parents=True, exist_ok=True)
            self._set_repository(job_id, definition.repository_id, "downloading",
                                 phase="downloading", filename="")
            staged_artifacts = []
            for artifact in snapshot.artifacts:
                self._set_repository(job_id, definition.repository_id, "downloading",
                                     phase="downloading", filename=artifact.relative_path)
                if self._staged_file_valid(repository_dir, artifact):
                    staged = repository_dir / Path(artifact.relative_path).name
                else:
                    cached = self.client.download(definition.repository_id, artifact, snapshot.revision)
                    try:
                        staged = self.staging.copy_download(cached, repository_dir,
                                                            artifact.relative_path, artifact.file_size)
                    except PermissionError as error:
                        raise ModelInstallationError("MODEL_WRITE_PERMISSION_DENIED",
                                                     "モデルのステージング先へ書き込めませんでした。") from error
                    except OSError as error:
                        raise ModelInstallationError("MODEL_FILE_CORRUPTED",
                                                     "ダウンロードしたモデルファイルが破損しています。") from error
                    completed_bytes += artifact.file_size or 0
                    completed_files += 1
                    repository_completed[definition.repository_id]["bytes"] += artifact.file_size or 0
                    repository_completed[definition.repository_id]["files"] += 1
                staged_artifacts.append((artifact, staged))
                with self._state_lock:
                    self._jobs[job_id].update(completedBytes=completed_bytes,
                                              completedFiles=completed_files)
                    for repository in self._jobs[job_id]["repositories"]:
                        if repository["repositoryId"] == definition.repository_id:
                            repository.update(
                                completedBytes=repository_completed[definition.repository_id]["bytes"],
                                completedFiles=repository_completed[definition.repository_id]["files"])

            self._set_repository(job_id, definition.repository_id, "validating",
                                 phase="validating", filename="")
            valid_models = []
            validation_errors = []
            for artifact, staged in staged_artifacts:
                if not artifact.is_model:
                    continue
                self._set_repository(job_id, definition.repository_id, "validating",
                                     phase="model_loading", filename=artifact.relative_path)
                digest = calculate_sha256(staged)
                if artifact.remote_sha256 and digest.casefold() != artifact.remote_sha256.casefold():
                    raise ModelInstallationError("MODEL_HASH_MISMATCH", "モデルファイルのハッシュが一致しません。")
                try:
                    validated = self.validator.validate(staged, artifact.relative_path, definition)
                except ModelInstallationError as error:
                    validation_errors.append(error)
                    LOGGER.warning("Candidate model excluded: repository=%s file=%s code=%s",
                                   definition.repository_id, artifact.relative_path, error.code)
                    staged.unlink(missing_ok=True)
                    continue
                selected = definition.selected_by_default
                classes = [{"id": class_id, "name": name,
                            "selectedByDefault": selected}
                           for class_id, name in validated.classes]
                valid_models.append({
                    "relativePath": validated.relative_path,
                    "localPath": (Path("lib") / definition.directory_name / staged.name).as_posix(),
                    "sha256": digest,
                    "fileSize": staged.stat().st_size,
                    "modifiedAtNs": staged.stat().st_mtime_ns,
                    "task": validated.task,
                    "selectedByDefault": selected,
                    "classes": classes,
                })
            if not valid_models:
                if definition.artifact_strategy == "fixed" and validation_errors:
                    raise validation_errors[-1]
                raise ModelInstallationError("MODEL_VALIDATION_FAILED",
                                             "必須リポジトリに有効なモデルがありません。")
            repository_manifest = {
                "repositoryId": definition.repository_id,
                "sourceUrl": definition.source_url,
                "revision": snapshot.revision,
                "license": snapshot.license,
                "required": definition.required,
                "defaultModel": definition.selected_by_default,
                "models": valid_models,
            }
            manifest_repositories.append(repository_manifest)
            context["completedRepositories"][definition.repository_id] = repository_manifest
            self._set_repository(job_id, definition.repository_id, "completed",
                                 phase="validating", filename="")

        self._set_phase(job_id, "installing")
        try:
            self.staging.publish(staging_root,
                                 [definition.directory_name for definition in MODEL_REPOSITORIES])
        except (OSError, shutil.Error) as error:
            raise ModelInstallationError("MODEL_WRITE_PERMISSION_DENIED",
                                         "モデルの配置先へ書き込めませんでした。") from error
        installed_at = datetime.now().astimezone().isoformat(timespec="seconds")
        manifest = {"schemaVersion": SCHEMA_VERSION, "installed": True,
                    "installedAt": installed_at, "repositories": manifest_repositories}
        self._set_phase(job_id, "manifest_writing")
        try:
            self.manifests.write(manifest)
        except OSError as error:
            raise ModelInstallationError("MODEL_MANIFEST_WRITE_FAILED",
                                         "インストール情報を保存できませんでした。") from error
        self.staging.clean(staging_root)
        with self._state_lock:
            self._jobs[job_id].update(status="completed", phase="completed",
                                      currentRepository="", currentFilename="",
                                      repositoryCount=len(manifest_repositories),
                                      modelCount=sum(len(item["models"]) for item in manifest_repositories))
        LOGGER.info("Hugging Face model setup completed: jobId=%s", job_id)

    def _set_repository(self, job_id, repository_id, status, phase, filename):
        with self._state_lock:
            state = self._jobs[job_id]
            state.update(phase=phase, currentRepository=repository_id, currentFilename=filename)
            for repository in state["repositories"]:
                if repository["repositoryId"] == repository_id:
                    repository["status"] = status
                    break

    def _set_phase(self, job_id, phase):
        with self._state_lock:
            self._jobs[job_id]["phase"] = phase

    @staticmethod
    def _initial_state(job_id):
        return {"jobId": job_id, "status": "running", "phase": "preparing",
                "totalBytes": 0, "completedBytes": 0, "totalFiles": 0,
                "completedFiles": 0, "currentRepository": "", "currentFilename": "",
                "repositories": [{"repositoryId": item.repository_id, "status": "waiting",
                                  "totalBytes": 0, "completedBytes": 0,
                                  "totalFiles": 0, "completedFiles": 0}
                                 for item in MODEL_REPOSITORIES], "error": None}

    @staticmethod
    def _copy_state(state):
        return {**state, "repositories": [dict(item) for item in state["repositories"]],
                "error": dict(state["error"]) if state.get("error") else None}

    @staticmethod
    def _staged_file_valid(repository_dir: Path, artifact) -> bool:
        path = repository_dir / Path(artifact.relative_path).name
        try:
            return path.is_file() and (artifact.file_size is None or path.stat().st_size == artifact.file_size)
        except OSError:
            return False
