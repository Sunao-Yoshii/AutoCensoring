"""Sequential Ultralytics detect and segment inference."""

import gc
import logging
from pathlib import Path

import numpy as np

from backend.domain.processing_error import ProcessingError

LOGGER = logging.getLogger(__name__)


class ModelRepository:
    def infer(self, models, rgb_array: np.ndarray, confidence: float):
        all_masks, detection_count = [], 0
        height, width = rgb_array.shape[:2]
        for selection in models:
            path = selection.path if hasattr(selection, "path") else Path(selection)
            expected_task = getattr(selection, "task", None)
            class_ids = tuple(getattr(selection, "class_ids", ()))
            model = None
            try:
                from ultralytics import YOLO
                LOGGER.debug("Model loading started: %s", path)
                model = YOLO(str(path), task=expected_task)
                task = str(getattr(model, "task", "") or expected_task or "")
                if task not in {"detect", "segment"}:
                    raise ProcessingError("MODEL_TASK_UNSUPPORTED", "対応していないモデルタスクです。", "model_loading")
            except ProcessingError:
                raise
            except Exception as error:
                raise ProcessingError("MODEL_LOAD_FAILED", "モデルの読み込みに失敗しました。", "model_loading") from error
            try:
                LOGGER.info("Model inference started: %s task=%s classes=%s", path.name, task, class_ids)
                results = model.predict(source=rgb_array, conf=confidence, verbose=False,
                                        retina_masks=True, classes=list(class_ids) or None)
                for result in results:
                    boxes = getattr(result, "boxes", None)
                    if task == "segment":
                        masks = getattr(result, "masks", None)
                        if masks is None:
                            continue
                        values = masks.data.cpu().numpy()
                        all_masks.extend(values)
                        detection_count += len(values)
                    elif boxes is not None:
                        coordinates = boxes.xyxy.cpu().numpy()
                        for x1, y1, x2, y2 in coordinates:
                            mask = np.zeros((height, width), dtype=np.uint8)
                            left = max(0, min(width, int(np.floor(x1))))
                            top = max(0, min(height, int(np.floor(y1))))
                            right = max(0, min(width, int(np.ceil(x2))))
                            bottom = max(0, min(height, int(np.ceil(y2))))
                            if right > left and bottom > top:
                                mask[top:bottom, left:right] = 1
                                all_masks.append(mask)
                                detection_count += 1
                LOGGER.info("Model inference completed: %s totalDetections=%d", path.name, detection_count)
            except ProcessingError:
                raise
            except Exception as error:
                raise ProcessingError("MODEL_INFERENCE_FAILED", "モデル推論中にエラーが発生しました。", "inference") from error
            finally:
                if model is not None:
                    del model
                gc.collect()
        return all_masks, detection_count
