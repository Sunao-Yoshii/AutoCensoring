"""Stable model setup failures exposed by the background-job API."""


class ModelInstallationError(RuntimeError):
    def __init__(self, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.details = details or {}


class ModelInstallationInProgressError(ModelInstallationError):
    def __init__(self):
        super().__init__("MODEL_INSTALLATION_IN_PROGRESS", "モデルのインストール処理が既に実行中です。")
