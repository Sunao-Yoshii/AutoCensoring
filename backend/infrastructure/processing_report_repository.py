"""Atomic JSON report persistence."""

import json
from pathlib import Path

from backend.domain.processing_error import ProcessingError


class ProcessingReportRepository:
    """Write a directory processing report through a temporary file."""

    def write(self, output_directory: Path, report: dict) -> Path:
        """Write and atomically replace processing_report.json."""

        path = output_directory / "processing_report.json"
        temporary = output_directory / ".processing_report.json.writing"
        try:
            output_directory.mkdir(parents=True, exist_ok=True)
            temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temporary.replace(path)
            return path
        except OSError as error:
            temporary.unlink(missing_ok=True)
            raise ProcessingError("OUTPUT_WRITE_FAILED", "処理レポートの保存に失敗しました。", "report_writing") from error
