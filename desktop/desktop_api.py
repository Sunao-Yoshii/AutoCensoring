"""Small native operations exposed to the trusted Vue frontend."""

import logging
import os
from pathlib import Path
import webbrowser

MODEL_SOURCE_URLS = {
    "https://huggingface.co/01miku/anime-nsfw-segm-yolo26",
    "https://huggingface.co/NSFW-API/NSFW_Segmentation",
    "https://huggingface.co/erax-ai/EraX-NSFW-V1.0",
}
LOGGER = logging.getLogger(__name__)


class DesktopApi:
    """Expose allowlisted desktop operations to pywebview JavaScript."""

    def open_external_url(self, url: str) -> bool:
        """Open the model page externally when the exact allowlisted URL is requested."""

        if url not in MODEL_SOURCE_URLS:
            LOGGER.warning("Rejected non-allowlisted external URL request")
            return False
        return webbrowser.open(url, new=2)

    def close_application(self) -> bool:
        """Close the current pywebview window at the user's explicit request."""

        import webview
        if not webview.windows:
            return False
        webview.windows[0].destroy()
        return True

    def open_native_path(self, path_value: str) -> bool:
        """Open an existing output file or directory in Windows Explorer."""

        try:
            path = Path(path_value).resolve(strict=True)
        except (OSError, TypeError, ValueError):
            LOGGER.warning("Rejected invalid native path request")
            return False
        target = path.parent if path.is_file() else path if path.is_dir() else None
        if target is None or target.name.casefold() != "censored":
            LOGGER.warning("Rejected native path outside a Censored output directory")
            return False
        os.startfile(str(target))
        return True
