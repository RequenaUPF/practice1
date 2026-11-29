"""FastAPI entry point.  Run:  uvicorn app.main:app --reload"""
from fastapi import FastAPI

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
