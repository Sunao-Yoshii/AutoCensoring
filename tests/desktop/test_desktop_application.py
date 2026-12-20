"""Tests for desktop startup sequencing and window configuration."""

from threading import Event
from unittest.mock import MagicMock, Mock

import pytest

import desktop.desktop_application as desktop_module
from backend.infrastructure.application_paths import ApplicationPaths
from desktop.desktop_application import BackendStartupError, DesktopApplication
from desktop.desktop_api import DesktopApi


def test_window_is_created_only_after_backend_is_ready(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(ApplicationPaths, "for_runtime", lambda: ApplicationPaths(tmp_path))
    events: list[str] = []
    server = Mock()
    server.base_url = "http://127.0.0.1:43210"
    server.start.side_effect = lambda: events.append("start")
    server.is_ready.side_effect = lambda: events.append("ready") or True
    monkeypatch.setattr(
        desktop_module.webview,
        "create_window",
        lambda *args, **kwargs: events.append("window") or MagicMock(),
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
    create_window = Mock(return_value=MagicMock())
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
    monkeypatch.setattr(desktop_module.webview, "create_window", Mock(return_value=MagicMock()))
    monkeypatch.setattr(desktop_module.webview, "start", start)

    application = DesktopApplication(server)
    before_show = desktop_module.webview.create_window.return_value.events.before_show
    application._create_window()

    start.assert_called_once_with(debug=True)
    before_show.__iadd__.assert_called_once_with(application._bind_native_drop)


def test_backend_start_failure_has_specific_error() -> None:
    server = Mock()
    server.start.side_effect = OSError("bind failed")

    with pytest.raises(BackendStartupError):
        DesktopApplication(server)._start_backend()


def settings_window():
    from webview.event import Event as WebviewEvent

    window = Mock()
    window.events.closing = WebviewEvent(window, should_lock=True)
    window.events.loaded = Event()
    DesktopApplication._bind_settings_close(window)
    return window


def test_close_waits_for_save_and_ignores_repeated_close_requests() -> None:
    window = settings_window()
    assert not window.events.closing.set()  # No loaded frontend to save yet.
    window.events.loaded.set()
    requested, closed = Event(), Event()
    window.evaluate_js.side_effect = lambda script, callback: requested.set()
    window.destroy.side_effect = closed.set

    assert window.events.closing.set()  # pywebview cancels the initial close.
    assert requested.wait(2)
    assert window.events.closing.set()
    window.destroy.assert_not_called()
    window.evaluate_js.assert_called_once()
    window.evaluate_js.call_args.kwargs["callback"](True)

    assert closed.wait(2)
    assert not window.events.closing.set()  # Allow the final native close.
    window.create_confirmation_dialog.assert_not_called()


@pytest.mark.parametrize("failure", ["rejected", "timeout", "exception"])
def test_save_failure_allows_cancelling_and_retrying_close(monkeypatch, failure) -> None:
    window = settings_window()
    window.events.loaded.set()
    # Run the workers inline to check state immediately after cancelling.
    monkeypatch.setattr(desktop_module, "Thread", lambda target, args=(), **kw:
                        Mock(start=lambda: target(*args)))
    monkeypatch.setattr(desktop_module, "SETTINGS_CLOSE_TIMEOUT_SECONDS", 0)
    window.create_confirmation_dialog.return_value = False
    if failure == "rejected":
        window.evaluate_js.side_effect = lambda script, callback: callback(False)
    elif failure == "exception":
        window.evaluate_js.side_effect = RuntimeError("renderer unavailable")

    assert window.events.closing.set()
    window.create_confirmation_dialog.assert_called_once()
    window.destroy.assert_not_called()

    window.evaluate_js.side_effect = lambda script, callback: callback(True)
    assert window.events.closing.set()
    window.destroy.assert_called_once()
    assert not window.events.closing.set()
