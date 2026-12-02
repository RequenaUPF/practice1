"""FastAPI entry point.  Run:  uvicorn app.main:app --reload"""
import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.limits import BodySizeLimit
from app.routes import battle, color, image, jpeg, transcode, video

app = FastAPI(title="practice1 - the Monster API (S1, P1, S2, P2)",
              description="S1 (build your own JPEG) behind an API (P1), video endpoints for "
                          "the S2 MPEG-4 lab (/video/*) and P2 Codec Wars: transcoding, "
                          "encoding ladder, HLS streaming and a GUI at /ui/.",
              version="0.4.0")
app.add_middleware(BodySizeLimit)
app.include_router(color.router)
app.include_router(image.router)
app.include_router(jpeg.router)
app.include_router(battle.router)
app.include_router(video.router)
app.include_router(transcode.router)

# P2 ex 5-6: the HLS outputs (in DATA_DIR, the shared volume) and the GUI (static files)
transcode.STREAMS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/streams", StaticFiles(directory=transcode.STREAMS_DIR), name="streams")
app.mount("/ui", StaticFiles(directory=Path(__file__).parent / "static", html=True),
          name="ui")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/ui/")


@app.get("/health", tags=["health"])
def health():
    """Liveness probe: if this answers, the API process is up."""
    return {"status": "ok"}


log = logging.getLogger("uvicorn.error")


@app.exception_handler(RuntimeError)
async def ffmpeg_failed(request: Request, exc: RuntimeError):
    """ffmpeg refused the input. Full message in the server log, not in the answer
    (it contains internal paths)."""
    log.warning("ffmpeg failed on %s: %s", request.url.path, str(exc)[-500:])
    what = "video" if request.url.path.startswith("/video/") else "image"
    return JSONResponse({"detail": "ffmpeg could not process this %s" % what},
                        status_code=422)


@app.exception_handler(TimeoutError)
async def ffmpeg_timeout(request: Request, exc: TimeoutError):
    return JSONResponse({"detail": str(exc)}, status_code=504)
