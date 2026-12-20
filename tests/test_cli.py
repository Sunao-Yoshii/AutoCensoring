"""Regression tests for the headless entry point and cmd launcher."""

import json
import os
from pathlib import Path
import subprocess
from unittest.mock import Mock

import numpy as np
from PIL import Image
import pytest

import cli
from backend.application.image_processing_service import ImageProcessingService
from backend.application.model_discovery_service import ModelDiscoveryService
from backend.infrastructure.application_paths import ApplicationPaths
from backend.infrastructure.model_repository import ModelRepository
from backend.infrastructure.native_path_registry import NativePathRegistry


@pytest.fixture
def configured(tmp_path, monkeypatch):
    paths = ApplicationPaths(tmp_path / "インストール先")
    model = paths.model_lib_dir / "repo" / "selected.pt"
    model.parent.mkdir(parents=True)
    model.touch()
    (model.parent / "unused.onnx").touch()
    settings = {
        "models": [{"modelId": "repo/selected.pt", "classIds": [2]}],
        "mosaicBlockPercent": 6.0,
        "maskBufferPercent": 1.1,
        "featherPercent": 0.2,
        "confidenceThreshold": 0.62,
        "minimumDetectionAreaPercent": 0.003,
    }
    paths.application_settings_path.write_text(
        json.dumps({"schemaVersion": 1, "processingSettings": settings}), encoding="utf-8"
    )
    source = tmp_path / "元画像 & test" / "画像 1.png"
    source.parent.mkdir()
    image = Image.fromarray(np.tile(np.arange(200, dtype=np.uint8), (120, 1)))
    image.convert("RGB").save(source)
    monkeypatch.setattr(ApplicationPaths, "for_runtime", lambda: paths)
    factory = Mock(return_value=Mock(task="segment", names={2: "target"}))
    discovery = ModelDiscoveryService(paths, factory)
    monkeypatch.setattr(cli, "ModelDiscoveryService", lambda _: discovery)
    return paths, source, settings, discovery, factory


def test_single_matches_gui_and_leaves_preview_and_settings_intact(configured, monkeypatch, tmp_path):
    paths, source, settings, discovery, factory = configured
    monkeypatch.chdir(tmp_path)
    original = source.read_bytes()
    stored = paths.application_settings_path.read_bytes()
    mask = np.zeros((120, 200), dtype=np.uint8)
    mask[20:80, 30:150] = 1
    infer = Mock(return_value=([mask], 1))
    monkeypatch.setattr(ModelRepository, "infer", infer)

    registry = NativePathRegistry()
    gui = ImageProcessingService(registry, paths, discovery=discovery)
    entry = registry.register(str(source))
    gui.process_single(entry.input_id, settings)
    preview = gui.preview_path(entry.input_id)
    expected = preview.read_bytes()

    assert cli.main([str(source)]) == 0
    destination = source.parent / "Censored" / source.name
    assert destination.read_bytes() == expected == preview.read_bytes()
    with Image.open(destination) as result, Image.open(source) as image:
        assert result.convert("RGB").tobytes() != image.tobytes()
    assert source.read_bytes() == original
    assert paths.application_settings_path.read_bytes() == stored
    assert infer.call_count == 2
    models, _, confidence = infer.call_args.args
    assert confidence == 0.62
    assert [(m.model_id, m.class_ids) for m in models] == [("repo/selected.pt", (2,))]
    factory.assert_called_once_with(str(paths.model_lib_dir / "repo" / "selected.pt"))


def test_undetected_file_and_non_recursive_directory(configured, monkeypatch):
    _, source, settings, _, _ = configured
    monkeypatch.setattr(ModelRepository, "infer", Mock(return_value=([], 0)))
    assert cli.main([str(source)]) == 0
    output = source.parent / "Censored"
    assert not output.exists()

    nested = source.parent / "nested"
    nested.mkdir()
    (nested / source.name).write_bytes(source.read_bytes())
    assert cli.main([str(source.parent)]) == 0
    assert (output / "未検出" / source.name).read_bytes() == source.read_bytes()
    report = json.loads((output / "processing_report.json").read_text(encoding="utf-8"))
    assert report["settings"] == settings
    assert report["totalFiles"] == report["undetectedFiles"] == 1
    (source.parent / "broken.jpg").write_bytes(b"invalid")
    assert cli.main([str(source.parent)]) == 1
    report = json.loads((output / "processing_report.json").read_text(encoding="utf-8"))
    assert report["failedFiles"] == report["undetectedFiles"] == 1


@pytest.mark.parametrize("problem", ["missing", "corrupt", "version", "empty", "model", "class", "number"])
def test_cui_never_substitutes_defaults(configured, problem):
    paths, source, settings, _, _ = configured
    path = paths.application_settings_path
    if problem == "missing":
        path.unlink()
    elif problem == "corrupt":
        path.write_text("{", encoding="utf-8")
    else:
        if problem == "empty":
            settings["models"] = []
        elif problem == "model":
            settings["models"].append({"modelId": "missing.pt", "classIds": [2]})
        elif problem == "class":
            settings["models"][0]["classIds"].append(99)
        elif problem == "number":
            settings["confidenceThreshold"] = 2
        path.write_text(json.dumps({"schemaVersion": 99 if problem == "version" else 1,
                                    "processingSettings": settings}), encoding="utf-8")
    assert cli.main([str(source)]) == 3
    assert not (source.parent / "Censored").exists()


def test_requires_one_absolute_image_or_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    unsupported = tmp_path / "text.txt"
    unsupported.touch()
    for args in ([], ["."], ["--help"], [str(tmp_path)] * 2,
                 [str(unsupported)], [str(tmp_path / "missing.png")]):
        assert cli.main(args) == 2


@pytest.mark.skipif(os.name != "nt", reason="Windows command prompt")
def test_bat_uses_its_own_directory_and_preserves_quoted_path(tmp_path):
    root = Path(__file__).resolve().parents[1]
    if not (root / ".venv/Scripts/python.exe").exists():
        pytest.skip("requires the local Windows runtime")
    bat = root / "AutoCensoring-CUI.bat"
    target = tmp_path / "存在しない & path (1)!"

    def run(args):
        return subprocess.run(f'cmd.exe /d /v:off /s /c ""{bat}" {args}"',
                              cwd=tmp_path, capture_output=True, timeout=30)

    assert run("").returncode == 2
    assert run('"one" "two"').returncode == 2
    result = run(f'"{target}\\"')
    assert result.returncode == 2
    assert b"& path (1)!" in result.stderr
