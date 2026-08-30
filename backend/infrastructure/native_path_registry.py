"""Server-owned registry for paths accepted through native pywebview drop."""

import threading
import uuid
from dataclasses import dataclass
from pathlib import Path

from backend.domain.processing_error import ProcessingError


@dataclass(frozen=True, slots=True)
class NativeInput:
    """Represent one trusted native file or directory reference."""

    input_id: str
    path: Path
    input_type: str


class NativePathRegistry:
    """Map opaque identifiers to resolved paths supplied only by pywebview."""

    def __init__(self) -> None:
        self._entries: dict[str, NativeInput] = {}
        self._lock = threading.Lock()

    def register(self, path_value: str) -> NativeInput:
        """Validate and register one existing native path."""

        path = Path(path_value).resolve(strict=True)
        input_type = "directory" if path.is_dir() else "file" if path.is_file() else "invalid"
        if input_type == "invalid":
            raise ProcessingError("INVALID_INPUT_REFERENCE", "入力パスを使用できません。")
        entry = NativeInput(str(uuid.uuid4()), path, input_type)
        with self._lock:
            self._entries[entry.input_id] = entry
        return entry

    def get(self, input_id: str, expected_type: str | None = None) -> NativeInput:
        """Resolve an opaque identifier and optionally require its type."""

        with self._lock:
            entry = self._entries.get(input_id)
        if entry is None or (expected_type and entry.input_type != expected_type):
            raise ProcessingError("INVALID_INPUT_REFERENCE", "入力参照が正しくありません。")
        return entry
