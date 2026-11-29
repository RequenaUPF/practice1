"""POST /jpeg/encode: the S1 mini-JPEG as a service."""
from fastapi import APIRouter, File, Form, UploadFile

from app.concurrency import heavy
from app.uploads import MAX_PIXELS_PYTHON, load_gray, save_upload
from services.ffmpeg_runner import job_dir
from services.jpeg import MiniJPEG
from services.metrics import psnr


def mini_jpeg_report(gray, quality):
    """Encode + decode with mini-JPEG and measure. CPU-bound: runs in a worker thread."""
    mj = MiniJPEG(quality)
    payload, shape = mj.encode(gray)
    decoded = mj.decode(payload, shape)
    pairs = mj.n_pairs(payload)
    est = pairs * MiniJPEG.BYTES_PER_PAIR
    p = psnr(gray, decoded)
    return {"width": shape[1], "height": shape[0], "quality": quality,
            "raw_bytes": gray.size, "rle_pairs": pairs, "estimated_bytes": est,
            "compression_ratio": round(gray.size / est, 2),
            "psnr_db": None if p == float("inf") else round(p, 2)}


router = APIRouter(prefix="/jpeg", tags=["jpeg"])


@router.post("/encode")
async def encode(file: UploadFile = File(...), quality: int = Form(50, ge=1, le=100)):
    """Encode the image (converted to grayscale) with mini-JPEG, decode it and report
    the size and the PSNR. Size = RLE pairs (no entropy coder; bytes are an estimate)."""
    with job_dir() as d:
        gray = load_gray(await save_upload(file, d, MAX_PIXELS_PYTHON))
    return await heavy(mini_jpeg_report, gray, quality)
