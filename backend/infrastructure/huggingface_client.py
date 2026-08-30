"""Narrow adapter around the official Hugging Face Hub client."""

import fnmatch
import os
from pathlib import Path, PurePosixPath

from backend.domain.model_artifact_definition import RemoteArtifact, RepositorySnapshot
from backend.domain.model_installation_error import ModelInstallationError
from backend.domain.model_repository_definition import ModelRepositoryDefinition


class HuggingFaceClient:
    def __init__(self, api=None, downloader=None, cache_dir: Path | None = None):
        if api is None or downloader is None:
            from huggingface_hub import HfApi, hf_hub_download
            api = api or HfApi()
            downloader = downloader or hf_hub_download
        self._api = api
        self._downloader = downloader
        self._cache_dir = cache_dir
        self._token = os.environ.get("HF_TOKEN") or None

    def inspect(self, definition: ModelRepositoryDefinition) -> RepositorySnapshot:
        try:
            info = self._api.model_info(
                definition.repository_id,
                files_metadata=True,
                token=self._token,
            )
        except Exception as error:
            raise self._translate_error(error, "REPOSITORY_INFO_FAILED",
                                        "Hugging Faceからモデル情報を取得できませんでした。") from error
        revision = str(getattr(info, "sha", "") or "")
        if not revision:
            raise ModelInstallationError("REPOSITORY_INFO_FAILED", "リポジトリのリビジョンを取得できませんでした。")
        siblings = tuple(getattr(info, "siblings", ()) or ())
        selected = self._select_artifacts(definition, siblings)
        if not any(item.is_model for item in selected):
            raise ModelInstallationError(
                "MODEL_ARTIFACT_NOT_FOUND",
                "リポジトリ内に利用可能なモデルファイルが見つかりませんでした。",
            )
        card_data = getattr(info, "card_data", None)
        license_value = getattr(card_data, "license", None) if card_data is not None else None
        return RepositorySnapshot(definition.repository_id, revision,
                                  license_value or definition.license, tuple(selected))

    def download(self, repository_id: str, artifact: RemoteArtifact, revision: str) -> Path:
        try:
            value = self._downloader(
                repo_id=repository_id,
                filename=artifact.relative_path,
                revision=revision,
                token=self._token,
                cache_dir=str(self._cache_dir) if self._cache_dir else None,
            )
            return Path(value)
        except Exception as error:
            raise self._translate_error(error, "MODEL_DOWNLOAD_FAILED",
                                        "モデルのダウンロードに失敗しました。") from error

    @staticmethod
    def _select_artifacts(definition, siblings) -> list[RemoteArtifact]:
        records = []
        for sibling in siblings:
            name = str(getattr(sibling, "rfilename", "") or "")
            if not name:
                continue
            if definition.artifact_strategy == "fixed" and name not in definition.fixed_files:
                continue
            if definition.artifact_strategy == "discover" and not any(
                    fnmatch.fnmatch(name.casefold(), pattern.casefold()) for pattern in definition.include_patterns):
                continue
            pure = PurePosixPath(name)
            lowered_parts = tuple(part.casefold() for part in pure.parts[:-1])
            lowered_name = pure.name.casefold()
            if definition.artifact_strategy == "discover" and (
                any("train" in part or "runs" in part for part in lowered_parts)
                or "last" in lowered_name or "checkpoint" in lowered_name
                or "sample" in lowered_name or "test" in lowered_name
                or any("sample" in part or "test" in part for part in lowered_parts)
            ):
                continue
            suffix = pure.suffix.casefold()
            is_model = suffix in {".pt", ".onnx"}
            lfs = getattr(sibling, "lfs", None)
            size = getattr(sibling, "size", None) or getattr(lfs, "size", None)
            sha = getattr(lfs, "sha256", None) or getattr(lfs, "oid", None)
            if isinstance(sha, str) and sha.startswith("sha256:"):
                sha = sha.removeprefix("sha256:")
            records.append(RemoteArtifact(name, int(size) if size is not None else None,
                                          sha if isinstance(sha, str) and len(sha) == 64 else None,
                                          is_model))
        if definition.repository_id == "NSFW-API/NSFW_Segmentation":
            model_parents = {str(PurePosixPath(item.relative_path).parent)
                             for item in records if item.is_model}
            records = [item for item in records if item.is_model
                       or str(PurePosixPath(item.relative_path).parent) in model_parents]
        else:
            records = [item for item in records if item.is_model]
        return records

    @staticmethod
    def _translate_error(error, fallback_code, fallback_message):
        name = type(error).__name__
        status = getattr(getattr(error, "response", None), "status_code", None)
        if name in {"RepositoryNotFoundError", "RevisionNotFoundError"} or status == 404:
            return ModelInstallationError("REPOSITORY_NOT_FOUND", "モデルリポジトリが見つかりません。")
        if name in {"GatedRepoError", "DisabledRepoError"} or status in {401, 403}:
            return ModelInstallationError("HUGGINGFACE_AUTH_REQUIRED",
                                          "モデルの取得にHugging Faceの認証が必要です。")
        if name in {"ConnectError", "ConnectionError", "ConnectTimeout", "ReadTimeout",
                    "TimeoutException", "ProxyError", "NetworkError"}:
            return ModelInstallationError("HUGGINGFACE_CONNECTION_FAILED",
                                          "Hugging Faceへ接続できませんでした。")
        return ModelInstallationError(fallback_code, fallback_message)
