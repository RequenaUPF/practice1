"""POST /image/resize and POST /image/chroma: image in, image out (PNG)."""
import os
from enum import Enum

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from PIL import Image
from fastapi.responses import Response

from app.concurrency import heavy
from app.uploads import MAX_PIXELS, save_upload
from services.color import PIX_FMTS, ColorTranslator
from services.ffmpeg_runner import ffmpeg, job_dir

router = APIRouter(prefix="/image", tags=["image"])
ct = ColorTranslator()


class Algorithm(str, Enum):
    bicubic = "bicubic"         # ffmpeg's default
    bilinear = "bilinear"
    neighbor = "neighbor"
    lanczos = "lanczos"


class Chroma(str, Enum):
    s444 = "4:4:4"
    s422 = "4:2:2"
    s420 = "4:2:0"
    s411 = "4:1:1"


@router.post("/resize", response_class=Response,
             responses={200: {"content": {"image/png": {}}}})
async def resize(file: UploadFile = File(...),
                 width: int = Form(..., ge=1, le=8192),
                 height: int = Form(-1, ge=-1, le=8192,
                                    description="-1 keeps the aspect ratio"),
                 algorithm: Algorithm = Form(Algorithm.bicubic)):
    """Resize with ffmpeg's `scale` filter and return a PNG."""
    with job_dir() as d:
        src = await save_upload(file, d)
        # the output also has a pixel limit: 2500x2500 -> 8192x8192 was a 500 MB ffmpeg (A7)
        with Image.open(src) as im:
            w, h = im.size
        out_h = height if height > 0 else round(h * width / w)
        if width * out_h > MAX_PIXELS:
            raise HTTPException(413, "output too large: %dx%d, the limit is %d pixels"
                                % (width, out_h, MAX_PIXELS))
        dst = d / "resized.png"
        vf = "scale=%d:%d:flags=%s" % (width, height, algorithm.value)
        # -frames:v 1: an animated GIF has many frames, a PNG only one (attack A5)
        await heavy(ffmpeg, ["-i", src, "-frames:v", 1, "-vf", vf, dst])
        return Response(dst.read_bytes(), media_type="image/png")


@router.post("/chroma", response_class=Response,
             responses={200: {"content": {"image/png": {}}}})
async def chroma(file: UploadFile = File(...), scheme: Chroma = Form(Chroma.s420)):
    """Chroma subsampling round trip (RGB -> YUV scheme -> RGB), returned as PNG.

    Header `X-FFV1-Bytes`: size of the same picture stored losslessly (ffv1) with that scheme,
    so you can see how much the subsampling saves.
    """
    with job_dir() as d:
        src = await save_upload(file, d)
        dst = d / "chroma.png"
        ffv1 = d / "lossless.mkv"
        await heavy(ct.subsample, src, dst, scheme.value)
        await heavy(ct.export_pix_fmt, src, ffv1, PIX_FMTS[scheme.value])
        headers = {"X-Chroma-Scheme": scheme.value, "X-FFV1-Bytes": str(os.path.getsize(ffv1))}
        return Response(dst.read_bytes(), media_type="image/png", headers=headers)
