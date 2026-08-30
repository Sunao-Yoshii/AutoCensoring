"""Tests for the initial Flask API and SPA hosting behavior."""

import pytest

from backend.app import create_app


@pytest.fixture()
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_health_api(client) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json["status"] == "ok"
    assert response.json["application"] == "AutoCensoring"
    assert response.json["version"]


def test_root_serves_vue_mount_point(client) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert b'id="app"' in response.data


def test_non_api_path_falls_back_to_spa(client) -> None:
    response = client.get("/future/view")

    assert response.status_code == 200
    assert b'id="app"' in response.data


def test_unknown_api_does_not_return_spa(client) -> None:
    response = client.get("/api/not-found")

    assert response.status_code == 404
    assert response.is_json
    assert response.json == {
        "error": {
            "code": "API_NOT_FOUND",
            "message": "指定されたAPIは存在しません。",
        }
    }
    assert b'id="app"' not in response.data


def test_unhandled_api_error_is_generalized() -> None:
    app = create_app()

    @app.get("/api/test-error")
    def raise_test_error():
        raise RuntimeError("sensitive implementation detail")

    response = app.test_client().get("/api/test-error")

    assert response.status_code == 500
    assert response.json == {
        "error": {
            "code": "INTERNAL_SERVER_ERROR",
            "message": "内部エラーが発生しました。",
        }
    }
    assert b"sensitive implementation detail" not in response.data
