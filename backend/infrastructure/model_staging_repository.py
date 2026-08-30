"""Model download staging, legacy migration, and repository publication."""

import shutil
from datetime import datetime
from pathlib import Path

from backend.infrastructure.application_paths import ApplicationPaths


class ModelStagingRepository:
    def __init__(self, paths: ApplicationPaths):
        self.paths = paths

    def directory(self, installation_id: str) -> Path:
        path = self.paths.data_dir / "tmp" / "model-download" / installation_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def migrate_legacy_models(self) -> None:
        lib = self.paths.model_lib_dir
        if not lib.is_dir():
            return
        candidates = [path for path in lib.iterdir()
                      if path.is_file() and path.suffix.casefold() in {".pt", ".onnx"}]
        if not candidates:
            return
        legacy = lib / "legacy"
        legacy.mkdir(exist_ok=True)
        for source in candidates:
            destination = legacy / source.name
            if destination.exists():
                destination = legacy / f"{source.stem}-migrated{source.suffix}"
            source.replace(destination)

    def copy_download(self, source: Path, repository_directory: Path,
                      relative_path: str, expected_size: int | None) -> Path:
        destination = repository_directory / Path(relative_path).name
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.is_file() and (expected_size is None or destination.stat().st_size == expected_size):
            return destination
        temporary = destination.with_name(f".{destination.name}.downloading")
        shutil.copyfile(source, temporary)
        if expected_size is not None and temporary.stat().st_size != expected_size:
            temporary.unlink(missing_ok=True)
            raise OSError("Downloaded file size mismatch")
        temporary.replace(destination)
        return destination

    def publish(self, staging_root: Path, repository_names: list[str]) -> None:
        self.paths.model_lib_dir.mkdir(parents=True, exist_ok=True)
        for name in repository_names:
            staged = staging_root / name
            destination = self.paths.model_lib_dir / name
            backup = None
            if destination.exists():
                timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
                backup = self.paths.model_lib_dir / f"{name}.backup-{timestamp}"
                for old in self.paths.model_lib_dir.glob(f"{name}.backup-*"):
                    if old.is_dir():
                        shutil.rmtree(old)
                destination.replace(backup)
            try:
                staged.replace(destination)
            except Exception:
                if backup and backup.exists() and not destination.exists():
                    backup.replace(destination)
                raise

    @staticmethod
    def clean(staging_root: Path) -> None:
        if staging_root.exists():
            shutil.rmtree(staging_root)
