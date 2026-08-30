"""Binary segmentation mask integration and boundary processing."""

import cv2
import numpy as np


class MaskProcessor:
    """Combine masks, remove noise, dilate, and feather their outer boundary."""

    def process(self, masks, width: int, height: int, minimum_percent: float,
                buffer_percent: float, feather_percent: float):
        """Return a float alpha mask and surviving connected-region count."""

        union = np.zeros((height, width), dtype=np.uint8)
        for mask in masks:
            array = np.asarray(mask, dtype=np.float32)
            if array.shape != (height, width):
                array = cv2.resize(array, (width, height), interpolation=cv2.INTER_NEAREST)
            union |= (array > 0.5).astype(np.uint8)
        minimum_area = width * height * minimum_percent / 100.0
        count, labels, stats, _ = cv2.connectedComponentsWithStats(union, connectivity=8)
        filtered = np.zeros_like(union)
        regions = 0
        for label in range(1, count):
            if stats[label, cv2.CC_STAT_AREA] >= minimum_area:
                filtered[labels == label] = 1
                regions += 1
        long_side = max(width, height)
        buffer_px = round(long_side * buffer_percent / 100.0)
        if buffer_px:
            size = buffer_px * 2 + 1
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
            filtered = cv2.dilate(filtered, kernel)
        alpha = filtered.astype(np.float32)
        feather_px = round(long_side * feather_percent / 100.0)
        if feather_px:
            kernel_size = feather_px * 2 + 1
            blurred = cv2.GaussianBlur(alpha, (kernel_size, kernel_size), sigmaX=max(0.5, feather_px / 2))
            alpha = np.maximum(alpha, blurred)
        return np.clip(alpha, 0.0, 1.0), regions
