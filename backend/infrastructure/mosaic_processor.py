"""Pixelation and masked image composition."""

import math

import cv2
import numpy as np
from PIL import Image


class MosaicProcessor:
    """Generate one whole-image mosaic and blend it through a final mask."""

    def apply(self, image: Image.Image, alpha_mask, block_percent: float) -> Image.Image:
        """Apply square pixelation to RGB while preserving source alpha."""

        rgba = image.convert("RGBA")
        rgb = np.asarray(rgba.convert("RGB"), dtype=np.uint8)
        height, width = rgb.shape[:2]
        block = max(1, round(max(width, height) * block_percent / 100.0))
        small = cv2.resize(
            rgb,
            (max(1, math.ceil(width / block)), max(1, math.ceil(height / block))),
            interpolation=cv2.INTER_AREA,
        )
        mosaic = cv2.resize(small, (width, height), interpolation=cv2.INTER_NEAREST)
        weight = np.asarray(alpha_mask, dtype=np.float32)[..., None]
        combined = np.rint(rgb * (1.0 - weight) + mosaic * weight).astype(np.uint8)
        result = Image.fromarray(combined, "RGB").convert("RGBA")
        result.putalpha(rgba.getchannel("A"))
        return result
