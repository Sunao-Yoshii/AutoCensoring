"""Best-effort safe image metadata preservation."""

import logging

import piexif
from PIL import Image

LOGGER = logging.getLogger(__name__)


class MetadataRepository:
    """Capture supported metadata while removing embedded original previews."""

    def read(self, image: Image.Image) -> dict:
        """Return save-compatible metadata without EXIF thumbnail data."""

        metadata = {}
        for key in ("icc_profile", "dpi", "comment", "xmp", "webp_lossless"):
            if key in image.info:
                metadata[key] = image.info[key]
        exif_bytes = image.info.get("exif")
        if exif_bytes:
            try:
                exif = piexif.load(exif_bytes)
                exif["thumbnail"] = None
                exif["1st"] = {}
                metadata["exif"] = piexif.dump(exif)
            except Exception:
                LOGGER.exception("EXIF metadata could not be sanitized; EXIF will be omitted")
        if image.format == "PNG":
            metadata["png_text"] = {
                key: value for key, value in image.info.items() if isinstance(value, str)
            }
        return metadata
