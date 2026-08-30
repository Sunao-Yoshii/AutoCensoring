"""Tests for allowlisted native desktop operations."""

from pathlib import Path

from desktop.desktop_api import DesktopApi, MODEL_SOURCE_URLS


def test_external_url_is_strictly_allowlisted(monkeypatch) -> None:
    opened: list[tuple[str, int]] = []
    monkeypatch.setattr(
        "desktop.desktop_api.webbrowser.open",
        lambda url, new: opened.append((url, new)) or True,
    )
    api = DesktopApi()

    allowed_url = sorted(MODEL_SOURCE_URLS)[0]
    assert api.open_external_url(allowed_url) is True
    assert api.open_external_url("https://example.com/") is False
    assert opened == [(allowed_url, 2)]


def test_only_censored_output_locations_can_be_opened(monkeypatch, tmp_path: Path) -> None:
    output = tmp_path / "Censored"
    output.mkdir()
    report = output / "processing_report.json"
    report.write_text("{}", encoding="utf-8")
    unrelated = tmp_path / "private"
    unrelated.mkdir()
    opened = []
    monkeypatch.setattr("desktop.desktop_api.os.startfile", lambda path: opened.append(path))
    api = DesktopApi()

    assert api.open_native_path(str(output)) is True
    assert api.open_native_path(str(report)) is True
    assert api.open_native_path(str(unrelated)) is False
    assert api.open_native_path(str(tmp_path / "missing")) is False
    assert opened == [str(output.resolve()), str(output.resolve())]
