"""Integration tests for the local Waitress server wrapper."""

import re
import time

import requests

from backend.infrastructure.flask_server import FlaskServer


def test_server_uses_dynamic_loopback_url_and_becomes_ready() -> None:
    server = FlaskServer()
    server.start()

    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline and not server.is_ready():
        time.sleep(0.05)

    assert server.is_ready()
    assert re.fullmatch(r"http://127\.0\.0\.1:\d+", server.base_url)
    assert not server.base_url.endswith(":5000")
    status = requests.get(
        f"{server.base_url}/api/model-installation/status",
        timeout=1,
    )
    assert status.status_code == 200
    assert "installed" in status.json()
