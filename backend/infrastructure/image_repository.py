"""Image loading, output encoding, and protected path generation."""

import shutil
from pathlib import Path

from PIL import Image, PngImagePlugin, UnidentifiedImageError

from backend.domain.processing_error import ProcessingError

SUPPORTED_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


class ImageRepository:
    """Read and write supported images without modifying source files."""

    def load(self, path: Path) -> tuple[Image.Image, str]:
        """Load one supported image fully into memory."""

        if path.suffix.lower() not in SUPPORTED_SUFFIXES:
            raise ProcessingError("UNSUPPORTED_IMAGE_FORMAT", "未対応の画像形式です。", "image_loading")
        try:
            with Image.open(path) as opened:
                opened.load()
                copied = opened.copy()
                copied.format = opened.format
                if opened.format == "WEBP":
                    with path.open("rb") as stream:
                        copied.info["webp_lossless"] = stream.read(16)[12:16] == b"VP8L"
                return copied, opened.format or path.suffix[1:].upper()
        except (UnidentifiedImageError, OSError) as error:
            raise ProcessingError("IMAGE_LOAD_FAILED", "画像ファイルを読み込めませんでした。", "image_loading") from error

    def save(self, image: Image.Image, path: Path, image_format: str, metadata: dict) -> None:
        """Encode an image in its original format with safe metadata."""

        path.parent.mkdir(parents=True, exist_ok=True)
        kwargs = {key: metadata[key] for key in ("icc_profile", "dpi", "comment", "exif", "xmp") if key in metadata}
        fmt = image_format.upper()
        output = image
        if fmt in {"JPEG", "JPG"}:
            output = image.convert("RGB")
            kwargs["quality"] = 95
            fmt = "JPEG"
        elif fmt == "WEBP":
            if metadata.get("webp_lossless"):
                kwargs["lossless"] = True
            else:
                kwargs["quality"] = 95
        elif fmt == "PNG":
            pnginfo = PngImagePlugin.PngInfo()
            for key, value in metadata.get("png_text", {}).items():
                pnginfo.add_text(key, value)
            kwargs["pnginfo"] = pnginfo
        temporary = path.with_name(f".{path.name}.writing")
        try:
            output.save(temporary, format=fmt, **kwargs)
            temporary.replace(path)
        except Exception as error:
            temporary.unlink(missing_ok=True)
            raise ProcessingError("OUTPUT_WRITE_FAILED", "画像の保存に失敗しました。", "output_writing") from error

    def output_path(self, source: Path) -> Path:
        """Return and verify the fixed Censored output path."""

        output = (source.parent / "Censored" / source.name).resolve()
        source = source.resolve()
        expected_parent = (source.parent / "Censored").resolve()
        if output == source or output.parent != expected_parent:
            raise ProcessingError("SOURCE_OVERWRITE_PROHIBITED", "元画像は上書きできません。")
        return output

    def copy_preview(self, preview: Path, output: Path) -> None:
        """Copy encoded preview bytes without copying filesystem timestamps."""

        temporary = output.with_name(f".{output.name}.writing")
        try:
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(preview, temporary)
            temporary.replace(output)
        except OSError as error:
            temporary.unlink(missing_ok=True)
            raise ProcessingError("OUTPUT_WRITE_FAILED", "画像の保存に失敗しました。", "output_writing") from error

    def copy_undetected(self, source: Path, output: Path) -> None:
        """Copy an undetected source image without preserving filesystem times."""

        temporary = output.with_name(f".{output.name}.writing")
        try:
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, temporary)
            temporary.replace(output)
        except OSError as error:
            temporary.unlink(missing_ok=True)
            raise ProcessingError("OUTPUT_WRITE_FAILED", "画像の保存に失敗しました。", "output_writing") from error

    def list_directory_images(self, directory: Path) -> list[Path]:
        """List only direct, non-symlink supported image files."""

        return sorted(
            (path for path in directory.iterdir()
             if path.is_file() and not path.is_symlink() and path.suffix.lower() in SUPPORTED_SUFFIXES),
            key=lambda path: path.name.casefold(),
        )
