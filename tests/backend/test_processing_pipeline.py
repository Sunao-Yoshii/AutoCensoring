"""Unit tests for the image-processing core and background-job safeguards."""

from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest
from PIL import Image

from backend.application.image_processing_service import ProcessingCoordinator
from backend.application.image_processing_service import ImageProcessingService
from backend.application.directory_processing_service import DirectoryProcessingService
from backend.application.model_discovery_service import ModelDiscoveryService, ResolvedModel
from backend.application.processing_job_service import ProcessingJobService
from backend.domain.processing_error import ProcessingError
from backend.domain.processing_settings import ProcessingSettings
from backend.infrastructure.application_paths import ApplicationPaths
from backend.infrastructure.image_repository import ImageRepository
from backend.infrastructure.mask_processor import MaskProcessor
from backend.infrastructure.mosaic_processor import MosaicProcessor
from backend.infrastructure.model_repository import ModelRepository
from backend.infrastructure.native_path_registry import NativePathRegistry


def valid_settings() -> dict:
    return {
        "mosaicBlockPercent": 1.0,
        "maskBufferPercent": 0.5,
        "featherPercent": 0.1,
        "confidenceThreshold": 0.3,
        "minimumDetectionAreaPercent": 0.001,
        "models": [{"modelId": "repository/model.pt", "classIds": [0, 1]}],
    }


def test_processing_settings_validate_ranges_and_model_selection() -> None:
    assert ProcessingSettings.from_dict(valid_settings()).model_filenames == ("repository/model.pt",)
    invalid = valid_settings() | {"confidenceThreshold": 1.01, "models": []}

    with pytest.raises(ProcessingError) as caught:
        ProcessingSettings.from_dict(invalid)

    assert caught.value.code == "INVALID_PROCESSING_SETTINGS"
    assert {item["field"] for item in caught.value.details} == {"confidenceThreshold", "models"}


def test_model_discovery_scans_one_level_supports_detect_and_uses_manifest_default(tmp_path: Path) -> None:
    lib = tmp_path / "data" / "lib"
    repository = lib / "erax-ai--EraX-NSFW-V1.0"
    repository.mkdir(parents=True)
    for name in ("segment.onnx", "detect.pt", "broken.pt"):
        (repository / name).write_bytes(name.encode())
    nested = repository / "nested"
    nested.mkdir()
    (nested / "ignored.pt").write_bytes(b"ignored")
    (tmp_path / "data" / "model_install.json").write_text(
        '{"repositories":[{"repositoryId":"erax-ai/EraX-NSFW-V1.0","models":['
        '{"localPath":"lib/erax-ai--EraX-NSFW-V1.0/detect.pt","task":"detect",'
        '"selectedByDefault":true,"classes":[{"id":0,"name":"anus","selectedByDefault":true}]}]}]}',
        encoding="utf-8")

    calls = []

    def factory(path):
        name = Path(path).name
        calls.append(name)
        if name == "broken.pt":
            raise ValueError("broken")
        return Mock(task="detect" if name == "detect.pt" else "segment",
                    names={0: "anus", 1: "nipple"})

    service = ModelDiscoveryService(ApplicationPaths(tmp_path), factory)
    models = service.list_models()
    assert [item["modelId"] for item in models] == [
        "erax-ai--EraX-NSFW-V1.0/detect.pt",
        "erax-ai--EraX-NSFW-V1.0/segment.onnx",
    ]
    assert [item["task"] for item in models] == ["detect", "segment"]
    assert models[0]["selectedByDefault"] is True
    assert models[0]["classes"][0]["selectedByDefault"] is True
    service.list_models()
    assert calls.count("detect.pt") == 1
    (repository / "detect.pt").write_bytes(b"changed-size")
    service.list_models()
    assert calls.count("detect.pt") == 2
    assert "ignored.pt" not in calls


def test_detect_boxes_are_converted_to_rectangular_masks(monkeypatch, tmp_path: Path) -> None:
    tensor = Mock()
    tensor.cpu.return_value.numpy.return_value = np.array([[1.2, 2.1, 5.8, 7.2]])
    model = Mock(task="detect")
    model.predict.return_value = [Mock(boxes=Mock(xyxy=tensor))]
    monkeypatch.setattr("ultralytics.YOLO", lambda *args, **kwargs: model)
    selection = ResolvedModel("repo/detect.pt", tmp_path / "detect.pt", "detect", (0,))

    masks, count = ModelRepository().infer([selection], np.zeros((10, 10, 3), dtype=np.uint8), 0.3)

    assert count == 1
    assert masks[0][2:8, 1:6].min() == 1
    assert masks[0].sum() == 30


def test_mask_processor_combines_filters_and_expands_regions() -> None:
    masks = [np.pad(np.ones((2, 2), dtype=np.float32), ((3, 5), (3, 5))),
             np.pad(np.ones((1, 1), dtype=np.float32), ((0, 9), (0, 9)))]
    alpha, regions = MaskProcessor().process(masks, 10, 10, 2.0, 10.0, 0.0)

    assert regions == 1
    assert alpha[3:5, 3:5].min() == 1.0
    assert alpha.sum() > 4


def test_mosaic_preserves_source_alpha_and_pixels_outside_mask() -> None:
    array = np.zeros((4, 4, 4), dtype=np.uint8)
    array[..., :3] = np.arange(4, dtype=np.uint8)[None, :, None] * 60
    array[..., 3] = 123
    image = Image.fromarray(array, "RGBA")
    mask = np.zeros((4, 4), dtype=np.float32)
    mask[:, :2] = 1

    result = np.asarray(MosaicProcessor().apply(image, mask, 50.0))

    assert np.all(result[..., 3] == 123)
    assert np.array_equal(result[:, 2:, :3], array[:, 2:, :3])
    assert not np.array_equal(result[:, :2, :3], array[:, :2, :3])


def test_image_repository_round_trips_png_alpha_and_text(tmp_path: Path) -> None:
    source = tmp_path / "input.png"
    image = Image.new("RGBA", (3, 2), (1, 2, 3, 99))
    image.save(source, pnginfo=None)
    loaded, image_format = ImageRepository().load(source)
    output = tmp_path / "Censored" / source.name
    ImageRepository().save(loaded, output, image_format, {"png_text": {"parameters": "test"}})

    with Image.open(output) as saved:
        assert saved.mode == "RGBA"
        assert saved.getpixel((0, 0))[3] == 99
        assert saved.info["parameters"] == "test"


def test_native_registry_rejects_unknown_or_wrong_type(tmp_path: Path) -> None:
    source = tmp_path / "input.png"
    source.write_bytes(b"x")
    registry = NativePathRegistry()
    entry = registry.register(str(source))
    assert registry.get(entry.input_id, "file").path == source.resolve()
    with pytest.raises(ProcessingError):
        registry.get(entry.input_id, "directory")


def test_directory_job_releases_global_lock_when_inspection_fails() -> None:
    directory = Mock()
    directory.inspect.side_effect = ProcessingError("INVALID_INPUT_REFERENCE", "bad")
    coordinator = ProcessingCoordinator()
    service = ProcessingJobService(directory, coordinator)

    with pytest.raises(ProcessingError):
        service.start("bad", valid_settings())

    assert coordinator.lock.acquire(False)
    coordinator.lock.release()


def test_single_pipeline_creates_preview_saves_output_and_preserves_source(tmp_path: Path) -> None:
    source = tmp_path / "sample.png"
    Image.new("RGBA", (12, 10), (10, 20, 30, 120)).save(source)
    original = source.read_bytes()
    registry = NativePathRegistry()
    entry = registry.register(str(source))
    discovery = Mock()
    discovery.validate_selection.return_value = [tmp_path / "model.pt"]
    models = Mock()
    mask = np.zeros((10, 12), dtype=np.float32)
    mask[2:8, 3:9] = 1
    models.infer.return_value = ([mask], 1)
    service = ImageProcessingService(
        registry, ApplicationPaths(tmp_path), discovery=discovery, models=models
    )

    processed = service.process_single(entry.input_id, valid_settings())
    saved = service.save_single(entry.input_id)

    assert processed["status"] == "processed"
    assert processed["detectionCount"] == 1
    assert (tmp_path / "data" / "tmp" / "current_preview.png").is_file()
    assert Path(saved["outputPath"]) == tmp_path / "Censored" / source.name
    assert Path(saved["outputPath"]).is_file()
    assert source.read_bytes() == original


def test_directory_pipeline_separates_results_and_writes_report(tmp_path: Path) -> None:
    for name in ("detected.png", "undetected.png", "broken.png"):
        Image.new("RGB", (4, 4), "white").save(tmp_path / name)
    (tmp_path / "ignored.txt").write_text("ignored", encoding="utf-8")
    nested = tmp_path / "nested"
    nested.mkdir()
    Image.new("RGB", (4, 4), "white").save(nested / "nested.png")
    registry = NativePathRegistry()
    entry = registry.register(str(tmp_path))
    image_service = Mock()

    def render(path, settings):
        del settings
        if path.name == "broken.png":
            raise ProcessingError("IMAGE_LOAD_FAILED", "画像ファイルを読み込めませんでした。", "image_loading")
        image = Image.open(path).copy()
        if path.name == "detected.png":
            return image, "PNG", {}, image, 1
        return image, "PNG", {}, None, 0

    image_service.render.side_effect = render
    service = DirectoryProcessingService(registry, image_service)
    updates = []
    result = service.process(entry.input_id, ProcessingSettings.from_dict(valid_settings()),
                             lambda *values: updates.append(values))

    output = tmp_path / "Censored"
    assert result["status"] == "completed"
    assert (result["totalFiles"], result["censoredFiles"], result["undetectedFiles"],
            result["failedFiles"]) == (3, 1, 1, 1)
    assert (output / "detected.png").is_file()
    assert (output / "未検出" / "undetected.png").is_file()
    assert not (output / "broken.png").exists()
    assert not (output / "nested.png").exists()
    assert (output / "processing_report.json").is_file()
    assert result["failures"][0]["errorCode"] == "IMAGE_LOAD_FAILED"
    assert updates[-1][0] == 3
