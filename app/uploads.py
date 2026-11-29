"""Helpers shared by the endpoints that receive images."""
from pathlib import Path

import numpy as np
from fastapi import HTTPException, UploadFile
from PIL import Image

# Decompression bombs (attack A2): a 140 KB PNG can be 12000x12000 = 144 MP.
MAX_PIXELS = 4096 * 4096        # endpoints that only call ffmpeg
MAX_PIXELS_PYTHON = 2048 * 2048  # pure-Python mini-JPEG and /battle (~6 s at this size)


async def save_upload(file: UploadFile, workdir: Path, max_pixels: int = MAX_PIXELS) -> Path:
    """Write the uploaded image to `workdir` and check that it really is an image
    of at most `max_pixels`.

    The name on disk is always `input.png`: the client's file name is never used as a path.
    """
    data = await file.read()
    if not data:
        raise HTTPException(400, "empty file")
    path = workdir / "input.png"
    path.write_bytes(data)
    try:
        with Image.open(path) as im:
            im.verify()             # cheap integrity check, does not decode the pixels
        with Image.open(path) as im:
            w, h = im.size          # read from the header, still nothing decoded
    except Exception:
        raise HTTPException(400, "the file is not a valid image")
    if w * h > max_pixels:
        raise HTTPException(413, "image too large: %dx%d, the limit is %d pixels"
                            % (w, h, max_pixels))
    return path


def load_rgb(path: Path) -> np.ndarray:
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"))


def load_gray(path: Path) -> np.ndarray:
    with Image.open(path) as im:
        return np.asarray(im.convert("L"))
