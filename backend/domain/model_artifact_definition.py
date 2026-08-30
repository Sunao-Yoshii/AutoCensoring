"""Hugging Face artifact and validated-model value objects."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RemoteArtifact:
    relative_path: str
    file_size: int | None
    remote_sha256: str | None = None
    is_model: bool = True


@dataclass(frozen=True, slots=True)
class RepositorySnapshot:
    repository_id: str
    revision: str
    license: str | None
    artifacts: tuple[RemoteArtifact, ...]


@dataclass(frozen=True, slots=True)
class ValidatedModel:
    relative_path: str
    task: str
    classes: tuple[tuple[int, str], ...]
