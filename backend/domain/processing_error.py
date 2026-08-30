"""Typed application errors for image processing."""


class ProcessingError(RuntimeError):
    """Carry a stable API code, safe message, and processing stage."""

    def __init__(self, code: str, message: str, stage: str = "unknown", details=None):
        super().__init__(message)
        self.code = code
        self.stage = stage
        self.details = details or []


class ProcessingInProgressError(ProcessingError):
    """Indicate that the global image processing slot is occupied."""

    def __init__(self):
        super().__init__("PROCESSING_IN_PROGRESS", "別の画像処理が実行中です。")
