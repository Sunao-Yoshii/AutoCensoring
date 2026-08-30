"""Source-level guardrails for mandatory automatic setup UI."""

from pathlib import Path


def source(relative):
    return (Path(__file__).resolve().parents[2] / relative).read_text(encoding="utf-8")


def test_modal_is_static_automatic_and_has_retry_without_zip_ui() -> None:
    value = source("frontend/src/components/ModelInstallationModal.vue")
    assert "backdrop: 'static'" in value
    assert "keyboard: false" in value
    assert "hide.bs.modal" in value
    assert "event.preventDefault()" in value
    assert "await start()" in value
    assert "再試行" in value
    assert "アプリケーションを終了" in value
    assert "data-bs-dismiss" not in value
    assert "btn-close" not in value
    assert "dataTransfer.files" not in value
    assert ".zip" not in value


def test_api_uses_background_job_instead_of_multipart_upload() -> None:
    value = source("frontend/src/api/backendApi.js")
    assert "/model-installation/start" in value
    assert "/model-installation/jobs/" in value
    assert "FormData" not in value
    assert "onUploadProgress" not in value
