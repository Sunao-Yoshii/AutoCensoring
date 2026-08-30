"""Runtime application state."""

from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass(frozen=True, slots=True)
class ApplicationState:
    """Hold the small set of application metadata needed at startup."""

    application_name: str = "AutoCensoring"
    version: str = "0.1.0"
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
