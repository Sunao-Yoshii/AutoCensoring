"""Exercise native drop registration independently of the page DOM."""

from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

from desktop.desktop_application import DesktopApplication


class MessageEvent:
    def __iadd__(self, callback):
        self.callback = callback
        return self


def test_drop_listener_survives_page_reload_and_accepts_only_local_native_files(tmp_path):
    desktop = DesktopApplication()
    origin = "http://127.0.0.1:43210/"
    desktop._server = Mock(base_url=origin.rstrip("/"))
    window = Mock()
    messages = MessageEvent()
    window.native.webview.WebMessageReceived = messages
    notified = Event()
    window.evaluate_js.side_effect = lambda script: notified.set()
    desktop._bind_native_drop(window)

    image = tmp_path / "画像 [01].png"
    image.touch()
    args = SimpleNamespace(WebMessageAsJson='"FilesDropped"', Source="https://example.org/",
                           AdditionalObjects=[SimpleNamespace(Path=str(image))])
    messages.callback(None, args)
    args.Source = origin
    args.WebMessageAsJson = '"unrelated"'
    messages.callback(None, args)
    window.evaluate_js.assert_not_called()

    args.WebMessageAsJson = '"FilesDropped"'
    for path, kind in [(image, "file"), (tmp_path, "directory"), (image, "file")]:
        window.dom = Mock()  # Each navigation replaces the page DOM.
        args.AdditionalObjects = [SimpleNamespace(Path=str(path))]
        notified.clear()
        messages.callback(None, args)
        assert notified.wait(2)
        script = window.evaluate_js.call_args.args[0]
        assert "autocensoring-native-drop" in script
        assert f'"type": "{kind}"' in script
    assert window.evaluate_js.call_count == 3


def test_rejected_drop_does_not_prevent_next_file(tmp_path):
    desktop = DesktopApplication()
    image = tmp_path / "テスト.png"
    image.touch()
    unsupported = tmp_path / "text.txt"
    unsupported.touch()
    for paths in ([], [""], ["relative.png"], [str(image), str(unsupported)], [str(unsupported)]):
        assert "error" in desktop._drop_payload(paths)
    window = Mock()
    desktop._notify_drop(window, [str(tmp_path / "missing.png")])
    assert '"error"' in window.evaluate_js.call_args.args[0]
    payload = desktop._drop_payload([str(image)])
    assert desktop._native_paths.get(payload["inputId"], "file").path == image.resolve()
