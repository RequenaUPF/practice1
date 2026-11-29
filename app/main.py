"""FastAPI entry point.  Run:  uvicorn app.main:app --reload"""
from fastapi import FastAPI

app = FastAPI(title="practice1 - JPEG as a Service",
              description="S1 (build your own JPEG) behind an API.",
              version="0.1.0")


@app.get("/health")
def health():
    """Liveness probe: if this answers, the API process is up."""
    return {"status": "ok"}
