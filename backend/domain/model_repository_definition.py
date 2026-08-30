"""Declarative Hugging Face repository installation policies."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ModelRepositoryDefinition:
    repository_id: str
    required: bool
    artifact_strategy: str
    include_patterns: tuple[str, ...] = ()
    fixed_files: tuple[str, ...] = ()
    expected_tasks: tuple[str, ...] = ("segment", "detect")
    required_classes: tuple[str, ...] = ()
    selected_by_default: bool = False
    license: str | None = None

    @property
    def directory_name(self) -> str:
        return self.repository_id.replace("/", "--")

    @property
    def source_url(self) -> str:
        return f"https://huggingface.co/{self.repository_id}"


MODEL_REPOSITORIES = (
    ModelRepositoryDefinition(
        repository_id="01miku/anime-nsfw-segm-yolo26",
        required=True,
        artifact_strategy="discover",
        include_patterns=("*.pt", "*.onnx"),
        selected_by_default=False,
        license="mit",
    ),
    ModelRepositoryDefinition(
        repository_id="NSFW-API/NSFW_Segmentation",
        required=True,
        artifact_strategy="discover",
        include_patterns=("*.pt", "*.onnx", "*.yaml", "*.yml", "*.json"),
        selected_by_default=False,
    ),
    ModelRepositoryDefinition(
        repository_id="erax-ai/EraX-NSFW-V1.0",
        required=True,
        artifact_strategy="fixed",
        fixed_files=("erax_nsfw_yolo11m.pt",),
        expected_tasks=("detect",),
        required_classes=("anus", "make_love", "nipple", "penis", "vagina"),
        selected_by_default=True,
        license="apache-2.0",
    ),
)

SCHEMA_VERSION = 3
DEFAULT_REPOSITORY_ID = "erax-ai/EraX-NSFW-V1.0"
DEFAULT_MODEL_FILENAME = "erax_nsfw_yolo11m.pt"
