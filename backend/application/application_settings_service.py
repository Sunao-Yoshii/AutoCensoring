"""Validation, reconciliation, and persistence of processing preferences."""

import logging
import math

from backend.domain.processing_error import ProcessingError
from backend.infrastructure.application_settings_repository import ApplicationSettingsRepository

LOGGER = logging.getLogger(__name__)
SCHEMA_VERSION = 1
NUMERIC_FIELDS = (
    ("mosaicBlockPercent", 1.0, 0.1, 10.0),
    ("maskBufferPercent", 0.5, 0.0, 10.0),
    ("featherPercent", 0.1, 0.0, 2.0),
    ("confidenceThreshold", 0.30, 0.01, 1.0),
    ("minimumDetectionAreaPercent", 0.001, 0.0, 1.0),
)


class ApplicationSettingsService:
    """Own the persisted settings schema and installed-model reconciliation."""

    def __init__(self, discovery, repository: ApplicationSettingsRepository | None = None) -> None:
        self._discovery = discovery
        self._repository = repository or ApplicationSettingsRepository()

    def get(self) -> dict:
        """Load saved settings or derive first-run defaults from installed models."""

        models = self._discovery.list_models()
        document = self._repository.read()
        if document and document.get("schemaVersion") == SCHEMA_VERSION:
            stored = document.get("processingSettings")
            try:
                return self._normalize(stored, models, reject_unknown_models=False)
            except ProcessingError:
                LOGGER.warning("Stored application settings are invalid; defaults will be used")
        return self._defaults(models)

    def require_saved(self) -> dict:
        """Require the exact saved selection for unattended processing."""
        document = self._repository.read()
        if not document or document.get("schemaVersion") != SCHEMA_VERSION:
            raise ProcessingError("INVALID_APPLICATION_SETTINGS", "設定ファイルがないか、形式が正しくありません。")
        value = document.get("processingSettings")
        selections = value.get("models") if isinstance(value, dict) else None
        if not isinstance(selections, list) or not selections:
            raise ProcessingError("INVALID_APPLICATION_SETTINGS", "検出クラスが選択されていません。")
        model_ids = {item["modelId"] for item in selections
                     if isinstance(item, dict) and isinstance(item.get("modelId"), str)}
        models = self._discovery.list_models(model_ids=model_ids)
        return self._normalize(value, models, reject_unknown_models=True)

    def save(self, value: dict) -> dict:
        """Validate and persist a complete processing-settings snapshot."""

        normalized = self._normalize(
            value,
            self._discovery.list_models(),
            reject_unknown_models=True,
        )
        self._repository.write({
            "schemaVersion": SCHEMA_VERSION,
            "processingSettings": normalized,
        })
        LOGGER.info("Application settings saved: models=%d", len(normalized["models"]))
        return normalized

    def _defaults(self, models: list[dict]) -> dict:
        settings = {name: default for name, default, _, _ in NUMERIC_FIELDS}
        settings["models"] = [
            {
                "modelId": model["modelId"],
                "classIds": [item["id"] for item in model["classes"]
                             if item.get("selectedByDefault")],
            }
            for model in models
            if model.get("selectedByDefault")
        ]
        settings["models"] = [item for item in settings["models"] if item["classIds"]]
        return settings

    def _normalize(self, value: dict, models: list[dict], *, reject_unknown_models: bool) -> dict:
        if not isinstance(value, dict):
            raise ProcessingError("INVALID_APPLICATION_SETTINGS", "設定が正しくありません。")
        result, errors = {}, []
        for name, _, minimum, maximum in NUMERIC_FIELDS:
            try:
                number = float(value.get(name))
            except (TypeError, ValueError):
                errors.append({"field": name, "message": "数値で指定してください。"})
                continue
            if not math.isfinite(number) or not minimum <= number <= maximum:
                errors.append({"field": name, "message": f"{minimum}以上{maximum}以下で指定してください。"})
            result[name] = number

        available = {model["modelId"]: model for model in models}
        selections, seen = [], set()
        models_value = value.get("models")
        if not isinstance(models_value, list):
            errors.append({"field": "models", "message": "モデル選択が正しくありません。"})
            models_value = []
        for selection in models_value:
            if not isinstance(selection, dict) or not isinstance(selection.get("modelId"), str):
                errors.append({"field": "models", "message": "モデル選択が正しくありません。"})
                continue
            model_id = selection["modelId"]
            model = available.get(model_id)
            if model is None:
                if reject_unknown_models:
                    errors.append({"field": "models", "message": "存在しないモデルが指定されています。"})
                continue
            if model_id in seen:
                errors.append({"field": "models", "message": "同じモデルが重複しています。"})
                continue
            class_ids = selection.get("classIds")
            if (not isinstance(class_ids, list) or not class_ids
                    or not all(isinstance(item, int) and not isinstance(item, bool)
                               for item in class_ids)):
                errors.append({"field": "models", "message": "検出クラスが正しくありません。"})
                continue
            available_ids = {int(item["id"]) for item in model["classes"]}
            selected_ids = list(dict.fromkeys(class_ids))
            if reject_unknown_models and not set(selected_ids).issubset(available_ids):
                errors.append({"field": "models", "message": "存在しない検出クラスが指定されています。"})
                continue
            selected_ids = [item for item in selected_ids if item in available_ids]
            if selected_ids:
                selections.append({"modelId": model_id, "classIds": selected_ids})
                seen.add(model_id)
        if errors:
            raise ProcessingError(
                "INVALID_APPLICATION_SETTINGS",
                "設定が正しくありません。",
                details=errors,
            )
        result["models"] = selections
        return result
