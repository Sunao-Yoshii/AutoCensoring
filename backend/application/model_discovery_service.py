"""Discover one-level repository and legacy detect/segment models."""

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from backend.domain.processing_error import ProcessingError
from backend.domain.processing_settings import SelectedModel
from backend.infrastructure.application_paths import ApplicationPaths
from backend.infrastructure.model_manifest_repository import ModelManifestRepository

LOGGER = logging.getLogger(__name__)
SUPPORTED_MODEL_SUFFIXES = {".pt", ".onnx"}


@dataclass(frozen=True, slots=True)
class ModelInspectionCacheEntry:
    path: str
    file_size: int
    modified_at_ns: int
    is_valid: bool
    task: str | None
    classes: tuple[tuple[int, str], ...]
    error_message: str | None


@dataclass(frozen=True, slots=True)
class ResolvedModel:
    model_id: str
    path: Path
    task: str
    class_ids: tuple[int, ...]


class ModelDiscoveryService:
    def __init__(self, paths: ApplicationPaths | None = None, model_factory: Callable | None = None):
        self._paths = paths or ApplicationPaths.for_runtime()
        self._model_factory = model_factory
        self._cache: dict[str, ModelInspectionCacheEntry] = {}
        self._manifests = ModelManifestRepository(self._paths)

    def list_models(self, *, model_ids: set[str] | None = None) -> list[dict]:
        directory = self._paths.model_lib_dir
        if not directory.is_dir():
            return []
        manifest_metadata = self._manifest_metadata()
        models = []
        candidates = []
        for repository_dir in directory.iterdir():
            if not repository_dir.is_dir() or ".backup-" in repository_dir.name:
                continue
            candidates.extend(path for path in repository_dir.iterdir()
                              if path.is_file() and path.suffix.casefold() in SUPPORTED_MODEL_SUFFIXES)
        for path in sorted(candidates, key=lambda item: str(item).casefold()):
            model_id = path.relative_to(directory).as_posix()
            if model_ids is not None and model_id not in model_ids:
                continue
            metadata = manifest_metadata.get(model_id, {})
            entry = self._inspect(path)
            if not entry.is_valid:
                continue
            classes = metadata.get("classes") if metadata.get("task") == entry.task else None
            if not isinstance(classes, list):
                classes = [{"id": class_id, "name": name, "selectedByDefault": False}
                           for class_id, name in entry.classes]
            repository_id = metadata.get("repositoryId")
            if not repository_id:
                repository_id = "legacy" if path.parent.name == "legacy" else path.parent.name.replace("--", "/", 1)
            models.append({
                "modelId": model_id,
                "filename": path.name,
                "displayName": path.stem,
                "repositoryId": repository_id,
                "task": entry.task,
                "selectedByDefault": bool(metadata.get("selectedByDefault", False)),
                "classes": classes,
            })
        return models

    def validate_selection(self, selections: tuple[SelectedModel, ...]) -> list[ResolvedModel]:
        model_ids = {selection.model_id for selection in selections}
        available = {item["modelId"]: item for item in self.list_models(model_ids=model_ids)}
        resolved = []
        for selection in selections:
            item = available.get(selection.model_id)
            if item is None or Path(selection.model_id).is_absolute() or ".." in Path(selection.model_id).parts:
                raise ProcessingError("MODEL_NOT_FOUND", "指定されたモデルが見つかりません。")
            available_classes = {int(value["id"]) for value in item["classes"]}
            class_ids = selection.class_ids or tuple(sorted(available_classes))
            if not class_ids or not set(class_ids).issubset(available_classes):
                raise ProcessingError("INVALID_PROCESSING_SETTINGS", "検出クラスの選択が正しくありません。")
            resolved.append(ResolvedModel(selection.model_id,
                                          self._paths.model_lib_dir / selection.model_id,
                                          item["task"], class_ids))
        return resolved

    def _manifest_metadata(self) -> dict[str, dict]:
        manifest = self._manifests.read() or {}
        result = {}
        for repository in manifest.get("repositories", []):
            for model in repository.get("models", []):
                local = str(model.get("localPath", ""))
                model_id = Path(local).relative_to("lib").as_posix() if local.startswith("lib/") else ""
                if model_id:
                    result[model_id] = {**model, "repositoryId": repository.get("repositoryId")}
        return result

    def _inspect(self, path: Path) -> ModelInspectionCacheEntry:
        stat = path.stat()
        key = str(path.resolve()).casefold()
        cached = self._cache.get(key)
        if cached and cached.file_size == stat.st_size and cached.modified_at_ns == stat.st_mtime_ns:
            return cached
        try:
            factory = self._model_factory
            if factory is None:
                from ultralytics import YOLO
                factory = YOLO
            model = factory(str(path))
            task = str(getattr(model, "task", "") or "")
            names = getattr(model, "names", None)
            if isinstance(names, list):
                classes = tuple((index, str(name)) for index, name in enumerate(names))
            elif isinstance(names, dict):
                classes = tuple(sorted((int(index), str(name)) for index, name in names.items()))
            else:
                classes = ()
            valid = task in {"detect", "segment"} and bool(classes)
            error = None if valid else f"Unsupported model task or classes: {task}"
        except Exception as exception:
            valid, task, classes, error = False, None, (), str(exception)
        entry = ModelInspectionCacheEntry(str(path.resolve()), stat.st_size, stat.st_mtime_ns,
                                          valid, task, classes, error)
        self._cache[key] = entry
        if not valid:
            LOGGER.warning("Model excluded: path=%s reason=%s", path, error)
        return entry
