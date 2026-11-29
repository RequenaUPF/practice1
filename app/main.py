"""FastAPI entry point.  Run:  uvicorn app.main:app --reload"""
import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.limits import BodySizeLimit
from app.routes import battle, color, image, jpeg

app = FastAPI(title="practice1 - JPEG as a Service",
              description="S1 (build your own JPEG) behind an API.",
              version="0.2.0")
app.add_middleware(BodySizeLimit)
app.include_router(color.router)
app.include_router(image.router)
app.include_router(jpeg.router)
app.include_router(battle.router)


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
    return JSONResponse({"detail": "ffmpeg could not process this image"}, status_code=422)


@app.exception_handler(TimeoutError)
async def ffmpeg_timeout(request: Request, exc: TimeoutError):
    return JSONResponse({"detail": str(exc)}, status_code=504)
