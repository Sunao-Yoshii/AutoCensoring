"""Application-root-relative persistent paths."""

import sys
from dataclasses import dataclass
from pathlib import Path


def determine_application_root() -> Path:
    """Return the executable directory without depending on the current directory."""

    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


@dataclass(frozen=True, slots=True)
class ApplicationPaths:
    """Provide all model installation paths under one application root."""

    application_root: Path

    @classmethod
    def for_runtime(cls) -> "ApplicationPaths":
        """Create paths for the current source or frozen runtime."""

        return cls(determine_application_root())

    @property
    def data_dir(self) -> Path:
        """Return the installed data directory."""

        return self.application_root / "data"

    @property
    def model_lib_dir(self) -> Path:
        """Return the flat model library directory."""

        return self.data_dir / "lib"

    @property
    def package_dir(self) -> Path:
        """Return the retained source-package directory."""

        return self.data_dir / "packages"

    @property
    def installation_manifest_path(self) -> Path:
        """Return the installation manifest path."""

        return self.data_dir / "model_install.json"

    @property
    def application_settings_path(self) -> Path:
        """Return the persistent user-settings path."""

        return self.data_dir / "application_settings.json"
