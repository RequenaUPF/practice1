"""Helpers shared by the endpoints that receive images."""
from pathlib import Path

import numpy as np
from fastapi import HTTPException, UploadFile
from PIL import Image


async def save_upload(file: UploadFile, workdir: Path) -> Path:
    """Write the uploaded image to `workdir` and check that it really is an image.

    The name on disk is always `input.<ext>`: the client's file name is never used as a path.
    """
    data = await file.read()
    if not data:
        raise HTTPException(400, "empty file")
    path = workdir / "input.png"
    path.write_bytes(data)
    try:
        with Image.open(path) as im:
            im.verify()             # cheap integrity check, does not decode the pixels
    except Exception:
        raise HTTPException(400, "the file is not a valid image")
    return path


def load_rgb(path: Path) -> np.ndarray:
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"))


def load_gray(path: Path) -> np.ndarray:
    with Image.open(path) as im:
        return np.asarray(im.convert("L"))
