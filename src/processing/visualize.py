"""Картинка маски изменений для отладки (общая для Motion Lab и Live Trigger)."""
from __future__ import annotations

import numpy as np

COLOR_FIRED = (60, 60, 255)      # красный — сработали на этом кадре
COLOR_CAMERA = (150, 150, 150)   # серый — кадр подавлен как движение камеры
COLOR_MOTION = (60, 200, 255)    # жёлтый — движение в зоне
COLOR_CHANGED = (120, 220, 90)   # зелёный — просто изменённые пиксели


def _up(img: np.ndarray, k: int) -> np.ndarray:
    return img if k <= 1 else np.repeat(np.repeat(img, k, axis=0), k, axis=1)


def mask_image(result, shape: tuple, downscale: int = 1) -> np.ndarray:
    """BGR картинка размером shape[:2]: тусклая разница + цветная маска."""
    h, w = shape[:2]
    out = np.zeros((h, w, 3), np.uint8)
    if result is None or result.mask is None:
        return out
    k = max(1, int(downscale))
    diff = _up(np.clip(result.diff * 3, 0, 255).astype(np.uint8), k)
    mask = _up(result.mask, k)
    mh, mw = min(h, mask.shape[0]), min(w, mask.shape[1])
    out[:mh, :mw] = diff[:mh, :mw, None] // 3
    if result.fired:
        color = COLOR_FIRED
    elif result.camera_motion:
        color = COLOR_CAMERA
    elif result.motion:
        color = COLOR_MOTION
    else:
        color = COLOR_CHANGED
    out[:mh, :mw][mask[:mh, :mw]] = color
    return out
