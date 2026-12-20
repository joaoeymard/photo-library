from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp", ".gif", ".heic", ".heif"}
BITS = 256

def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

# Low-frequency DCT perceptual fingerprint (16x16 coefficients from 32x32 pixels).
_M = np.cos(np.pi / 32 * (np.arange(32)[None, :] + 0.5) * np.arange(16)[:, None])

def fingerprint(image):
    arr = np.asarray(image.convert("L").resize((32, 32), Image.Resampling.LANCZOS), dtype=float)
    dct = _M @ arr @ _M.T
    values = dct.flatten()
    bits = values > np.median(values[1:])
    bits[0] = False
    return np.packbits(bits).tobytes().hex()

def similarity(a, b):
    return 100 * (1 - (int(a, 16) ^ int(b, 16)).bit_count() / BITS)

def inspect(path, cache_dir, *, defer_thumbnail=False):
    digest = sha256(path)
    thumbnail_data = None
    with Image.open(path) as raw:
        date = raw.getexif().get(36867) or raw.getexif().get(306)
        image = ImageOps.exif_transpose(raw).convert("RGB")
        w, h = image.size
        phash = fingerprint(image)
        gray = np.asarray(image.convert("L").resize((256, 256)), dtype=float)
        lap = -4 * gray[1:-1, 1:-1] + gray[:-2, 1:-1] + gray[2:, 1:-1] + gray[1:-1, :-2] + gray[1:-1, 2:]
        sharpness = float(np.var(lap))
        brightness = float(gray.mean())
        thumb = cache_dir / (digest + ".jpg")
        if not thumb.exists():
            image.thumbnail((100, 100), Image.Resampling.LANCZOS)
            if defer_thumbnail:
                buffer = BytesIO()
                image.save(buffer, format="JPEG", quality=84, optimize=True)
                thumbnail_data = buffer.getvalue()
            else:
                image.save(thumb, quality=84, optimize=True)
    result = dict(sha=digest, phash=phash, width=w, height=h, captured=str(date or ""), sharpness=round(sharpness, 2),
                  brightness=round(brightness, 2), thumb=thumb.name)
    if defer_thumbnail:
        result["thumbnail_data"] = thumbnail_data
    return result
