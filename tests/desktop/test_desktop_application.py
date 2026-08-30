"""Tests for desktop startup sequencing and window configuration."""

from unittest.mock import Mock

import pytest

import desktop.desktop_application as desktop_module
from desktop.desktop_application import BackendStartupError, DesktopApplication
from desktop.desktop_api import DesktopApi


def test_window_is_created_only_after_backend_is_ready(monkeypatch) -> None:
    events: list[str] = []
    server = Mock()
    server.base_url = "http://127.0.0.1:43210"
    server.start.side_effect = lambda: events.append("start")
    server.is_ready.side_effect = lambda: events.append("ready") or True
    monkeypatch.setattr(
        desktop_module.webview,
        "create_window",
        lambda *args, **kwargs: events.append("window"),
    )
    monkeypatch.setattr(
        desktop_module.webview,
        "start",
        lambda *args, **kwargs: events.append("webview"),
    )

    DesktopApplication(server).run()

    assert events == ["start", "ready", "window", "webview"]


def test_window_uses_documented_configuration(monkeypatch) -> None:
    server = Mock(base_url="http://127.0.0.1:43210")
    create_window = Mock()
    monkeypatch.setattr(desktop_module.webview, "create_window", create_window)
    monkeypatch.setattr(desktop_module.webview, "start", Mock())

    DesktopApplication(server)._create_window()

    create_window.assert_called_once()
    args, kwargs = create_window.call_args
    assert args == ("AutoCensoring", "http://127.0.0.1:43210")
    assert kwargs == {
        "width": 1280,
        "height": 800,
        "min_size": (960, 600),
        "resizable": True,
        "fullscreen": False,
        "on_top": False,
        "confirm_close": False,
        "background_color": "#f8f9fa",
        "js_api": kwargs["js_api"],
    }
    assert isinstance(kwargs["js_api"], DesktopApi)


def test_webview_debug_mode_can_be_enabled_explicitly(monkeypatch) -> None:
    server = Mock(base_url="http://127.0.0.1:43210")
    start = Mock()
    monkeypatch.setenv("AUTOCENSORING_WEBVIEW_DEBUG", "true")
    monkeypatch.setattr(desktop_module.webview, "create_window", Mock())
    monkeypatch.setattr(desktop_module.webview, "start", start)

    DesktopApplication(server)._create_window()

    args, kwargs = start.call_args
    assert callable(args[0])
    assert args[1] is desktop_module.webview.create_window.return_value
    assert kwargs == {"debug": True}


def test_backend_start_failure_has_specific_error() -> None:
    server = Mock()
    server.start.side_effect = OSError("bind failed")

    with pytest.raises(BackendStartupError):
        DesktopApplication(server)._start_backend()
