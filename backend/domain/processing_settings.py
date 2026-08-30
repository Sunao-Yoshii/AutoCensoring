"""Validated mosaic, model, and class inference settings."""

from dataclasses import dataclass

from backend.domain.processing_error import ProcessingError


@dataclass(frozen=True, slots=True)
class SelectedModel:
    model_id: str
    class_ids: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class ProcessingSettings:
    mosaic_block_percent: float
    mask_buffer_percent: float
    feather_percent: float
    confidence_threshold: float
    minimum_detection_area_percent: float
    model_selections: tuple[SelectedModel, ...]

    @property
    def model_filenames(self) -> tuple[str, ...]:
        return tuple(item.model_id for item in self.model_selections)

    @classmethod
    def from_dict(cls, value: dict) -> "ProcessingSettings":
        if not isinstance(value, dict):
            raise ProcessingError("INVALID_PROCESSING_SETTINGS", "処理設定が正しくありません。")
        fields = (
            ("mosaicBlockPercent", 0.1, 10.0),
            ("maskBufferPercent", 0.0, 10.0),
            ("featherPercent", 0.0, 2.0),
            ("confidenceThreshold", 0.01, 1.0),
            ("minimumDetectionAreaPercent", 0.0, 1.0),
        )
        parsed, errors = {}, []
        for name, minimum, maximum in fields:
            try:
                number = float(value.get(name))
            except (TypeError, ValueError):
                errors.append({"field": name, "message": "数値で指定してください。"})
                continue
            if not minimum <= number <= maximum:
                errors.append({"field": name, "message": f"{minimum}以上{maximum}以下で指定してください。"})
            parsed[name] = number
        models_value = value.get("models")
        selections = []
        if isinstance(models_value, list):
            for item in models_value:
                if isinstance(item, str) and item:
                    selections.append(SelectedModel(item))
                elif isinstance(item, dict) and isinstance(item.get("modelId"), str):
                    class_ids = item.get("classIds")
                    if (not isinstance(class_ids, list) or not class_ids
                            or not all(isinstance(class_id, int) and not isinstance(class_id, bool)
                                       for class_id in class_ids)):
                        errors.append({"field": "models", "message": "検出クラスを1件以上選択してください。"})
                    else:
                        selections.append(SelectedModel(item["modelId"], tuple(dict.fromkeys(class_ids))))
                else:
                    errors.append({"field": "models", "message": "モデル選択が正しくありません。"})
        if not selections:
            errors.append({"field": "models", "message": "検出モデルを1件以上選択してください。"})
        if errors:
            raise ProcessingError("INVALID_PROCESSING_SETTINGS", "処理設定が正しくありません。",
                                  details=errors)
        return cls(parsed["mosaicBlockPercent"], parsed["maskBufferPercent"],
                   parsed["featherPercent"], parsed["confidenceThreshold"],
                   parsed["minimumDetectionAreaPercent"], tuple(selections))

    def to_dict(self) -> dict:
        return {
            "mosaicBlockPercent": self.mosaic_block_percent,
            "maskBufferPercent": self.mask_buffer_percent,
            "featherPercent": self.feather_percent,
            "confidenceThreshold": self.confidence_threshold,
            "minimumDetectionAreaPercent": self.minimum_detection_area_percent,
            "models": [{"modelId": item.model_id, "classIds": list(item.class_ids)}
                       for item in self.model_selections],
        }
