"""Validate downloaded Ultralytics detect and segment artifacts."""

import gc
from pathlib import Path

import numpy as np

from backend.domain.model_artifact_definition import ValidatedModel
from backend.domain.model_installation_error import ModelInstallationError
from backend.domain.model_repository_definition import ModelRepositoryDefinition


class ModelValidationService:
    def __init__(self, model_factory=None):
        self._model_factory = model_factory

    def validate(self, path: Path, relative_path: str,
                 definition: ModelRepositoryDefinition) -> ValidatedModel:
        model = None
        try:
            factory = self._model_factory
            if factory is None:
                from ultralytics import YOLO
                factory = YOLO
            model = factory(str(path))
            task = str(getattr(model, "task", "") or "")
            if task not in {"detect", "segment"} or task not in definition.expected_tasks:
                raise ModelInstallationError("MODEL_TASK_UNSUPPORTED", "対応していないモデルタスクです。")
            names = getattr(model, "names", None)
            if isinstance(names, list):
                classes = tuple((index, str(name)) for index, name in enumerate(names))
            elif isinstance(names, dict):
                classes = tuple(sorted((int(index), str(name)) for index, name in names.items()))
            else:
                classes = ()
            if not classes:
                raise ModelInstallationError("MODEL_VALIDATION_FAILED", "モデルのクラス情報を取得できませんでした。")
            available = {name.casefold() for _, name in classes}
            missing = [name for name in definition.required_classes if name.casefold() not in available]
            if missing:
                raise ModelInstallationError("MODEL_CLASS_MISSING", "モデルに必要なクラスがありません。",
                                             {"missingClasses": missing})
            if path.suffix.casefold() == ".onnx":
                model.predict(source=np.zeros((64, 64, 3), dtype=np.uint8),
                              imgsz=64, verbose=False)
            return ValidatedModel(relative_path, task, classes)
        except ModelInstallationError:
            raise
        except Exception as error:
            raise ModelInstallationError("MODEL_VALIDATION_FAILED",
                                         "ダウンロードしたファイルを対応モデルとして読み込めませんでした。") from error
        finally:
            if model is not None:
                del model
            gc.collect()
