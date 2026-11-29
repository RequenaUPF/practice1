# API container (ex 1, reviewed in ex 9: see AI_REVIEW.md)

# ---- stage 1: build the virtualenv (pip, wheels and caches stay in this stage)
FROM ubuntu:24.04 AS builder
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-venv \
    && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /venv
# requirements first: code changes do not invalidate this layer
COPY requirements.txt requirements-dev.txt /tmp/
RUN /venv/bin/pip install --no-cache-dir -r /tmp/requirements-dev.txt

# ---- stage 2: runtime (python3 only, no pip, no compilers)
FROM ubuntu:24.04
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home app \
    && mkdir /data /code && chown app /data /code
COPY --from=builder /venv /venv
WORKDIR /code
COPY --chown=app . .
# same UID as the FFmpeg container, so both can read/delete the files of the shared volume
USER app
ENV PATH=/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
