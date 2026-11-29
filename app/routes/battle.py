"""POST /battle: JPEG vs JPEG2000 at the same file size (S1 ex 9 as a service)."""
from fastapi import APIRouter, File, Form, UploadFile

from app.concurrency import heavy
from app.uploads import MAX_PIXELS_PYTHON, save_upload
from services.battle import battle as run_battle
from services.ffmpeg_runner import job_dir

router = APIRouter(tags=["battle"])


@router.post("/battle")
async def battle(file: UploadFile = File(...),
                 target_bytes: int = Form(12000, ge=500, le=10_000_000)):
    """Encode the image with JPEG and with JPEG2000 (libopenjpeg, 9/7 wavelet), each one as
    big as possible without exceeding `target_bytes`, and return PSNR and SSIM of both."""
    with job_dir() as d:
        src = await save_upload(file, d, MAX_PIXELS_PYTHON)
        results = await heavy(run_battle, src, target_bytes, d)
    ok = [r for r in results.values() if "psnr_db" in r]
    winner = max(ok, key=lambda r: r["psnr_db"])["codec"] if len(ok) == 2 else None
    return {"target_bytes": target_bytes, "results": results, "winner_by_psnr": winner}
