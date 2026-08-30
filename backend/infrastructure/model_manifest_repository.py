"""Version-3 installation manifest persistence and integrity checks."""

import json
from pathlib import Path

from backend.domain.model_repository_definition import (
    DEFAULT_MODEL_FILENAME,
    DEFAULT_REPOSITORY_ID,
    MODEL_REPOSITORIES,
    SCHEMA_VERSION,
)
from backend.infrastructure.application_paths import ApplicationPaths
from backend.infrastructure.file_hash_service import calculate_sha256


class ModelManifestRepository:
    def __init__(self, paths: ApplicationPaths):
        self.paths = paths

    def read(self) -> dict | None:
        try:
            value = json.loads(self.paths.installation_manifest_path.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else None
        except (OSError, json.JSONDecodeError):
            return None

    def write(self, manifest: dict) -> None:
        path = self.paths.installation_manifest_path
        temporary = path.with_name(".model_install.json.writing")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temporary.replace(path)
        except OSError:
            temporary.unlink(missing_ok=True)
            raise

    def status(self) -> dict:
        manifest = self.read()
        required_ids = [definition.repository_id for definition in MODEL_REPOSITORIES if definition.required]
        found_ids = set()
        model_count = 0
        default_model_valid = False
        valid = bool(manifest and manifest.get("schemaVersion") == SCHEMA_VERSION
                     and manifest.get("installed") is True)
        repositories = manifest.get("repositories", []) if isinstance(manifest, dict) else []
        for repository in repositories if isinstance(repositories, list) else []:
            if not isinstance(repository, dict):
                valid = False
                continue
            repository_id = repository.get("repositoryId")
            definition = next((item for item in MODEL_REPOSITORIES
                               if item.repository_id == repository_id), None)
            models = repository.get("models")
            directory = self.paths.model_lib_dir / str(repository_id).replace("/", "--")
            if definition is None or not directory.is_dir() or not isinstance(models, list) or not models:
                valid = False
                continue
            repository_valid = True
            for model in models:
                local_value = str(model.get("localPath", ""))
                local_path = (self.paths.data_dir / local_value).resolve()
                try:
                    if (not local_value.startswith("lib/")
                            or self.paths.model_lib_dir.resolve() not in local_path.parents
                            or not local_path.is_file()
                            or local_path.stat().st_size != int(model.get("fileSize", -1))):
                        repository_valid = False
                        break
                    recorded_mtime = model.get("modifiedAtNs")
                    if (recorded_mtime is None or local_path.stat().st_mtime_ns != int(recorded_mtime)):
                        if calculate_sha256(local_path).casefold() != str(model.get("sha256", "")).casefold():
                            repository_valid = False
                            break
                except (OSError, TypeError, ValueError):
                    repository_valid = False
                    break
                if (repository_id == DEFAULT_REPOSITORY_ID
                        and model.get("relativePath") == DEFAULT_MODEL_FILENAME):
                    if model.get("task") == "detect":
                        default_model_valid = True
                    else:
                        repository_valid = False
            if repository_valid:
                found_ids.add(repository_id)
                model_count += len(models)
            else:
                valid = False
        missing = [repository_id for repository_id in required_ids if repository_id not in found_ids]
        valid = valid and not missing and default_model_valid
        if not default_model_valid and DEFAULT_REPOSITORY_ID not in missing:
            missing.append(DEFAULT_REPOSITORY_ID)
        if not valid:
            return {"installed": False, "schemaVersion": SCHEMA_VERSION,
                    "requiredRepositories": required_ids, "missingRepositories": missing}
        return {"installed": True, "schemaVersion": SCHEMA_VERSION,
                "installedAt": manifest.get("installedAt", ""),
                "repositoryCount": len(found_ids), "modelCount": model_count,
                "defaultModel": {"repositoryId": DEFAULT_REPOSITORY_ID,
                                 "filename": DEFAULT_MODEL_FILENAME}}
