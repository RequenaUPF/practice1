"""Regression tests for the attacks of ex 10 (AI_ATTACKS.md): each one must stay fixed."""
import io

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from app import limits
from app.main import app

client = TestClient(app)


def png(w, h, mode="L"):
    buf = io.BytesIO()
    Image.new(mode, (w, h)).save(buf, format="PNG")
    return buf.getvalue()


# A1: huge upload
def test_upload_over_limit_is_413():
    big = b"\0" * (limits.MAX_UPLOAD + 1)
    r = client.post("/jpeg/encode", files={"file": ("x.png", big, "image/png")})
    assert r.status_code == 413


def test_chunked_upload_over_limit_is_413():
    def body():
        yield b'--zzz\r\nContent-Disposition: form-data; name="file"; filename="a.png"\r\n\r\n'
        for _ in range(limits.MAX_UPLOAD // (1 << 20) + 2):
            yield b"x" * (1 << 20)
        yield b"\r\n--zzz--\r\n"
    r = client.post("/jpeg/encode", content=body(),
                    headers={"Content-Type": "multipart/form-data; boundary=zzz"})
    assert r.status_code == 413


# A8: huge JSON
def test_json_over_limit_is_413():
    body = b'{"pixels":[' + b'{"r":1,"g":2,"b":3},' * 60000 + b'{"r":1,"g":2,"b":3}]}'
    r = client.post("/color/rgb-to-yuv", content=body,
                    headers={"Content-Type": "application/json"})
    assert r.status_code == 413


# A4: path traversal in the file name is harmless (the name is never used)
def test_traversal_file_name_is_ignored():
    r = client.post("/image/resize", data={"width": 4},
                    files={"file": ("../../../../etc/passwd", png(8, 8), "image/png")})
    assert r.status_code == 200
    assert Image.open(io.BytesIO(r.content)).size == (4, 4)


# A2: decompression bomb (tiny file, huge picture)
def test_bomb_is_rejected_before_decoding():
    bomb = png(12000, 12000)            # ~140 KB on disk, 144 megapixels
    assert len(bomb) < 200_000
    for path, data in (("/jpeg/encode", {}), ("/image/resize", {"width": 10}),
                       ("/battle", {"target_bytes": 5000})):
        r = client.post(path, data=data, files={"file": ("b.png", bomb, "image/png")})
        assert r.status_code == 413, path


def test_python_endpoints_have_a_lower_limit():
    img = png(2049, 2048)
    r = client.post("/jpeg/encode", files={"file": ("x.png", img, "image/png")})
    assert r.status_code == 413
    r = client.post("/image/resize", data={"width": 10},
                    files={"file": ("x.png", img, "image/png")})
    assert r.status_code == 200


# A6: one slow request must not freeze the API
def test_heavy_work_runs_off_the_event_loop(monkeypatch):
    import asyncio
    import time

    from app import concurrency

    async def scenario():
        slow = asyncio.create_task(concurrency.heavy(time.sleep, 0.5))
        t = time.monotonic()
        await asyncio.sleep(0.05)       # would take 0.5 s if `slow` blocked the loop
        waited = time.monotonic() - t
        await slow
        return waited
    assert asyncio.run(scenario()) < 0.3


def test_busy_server_answers_503(monkeypatch):
    import asyncio
    import time

    import pytest
    from fastapi import HTTPException

    from app import concurrency

    async def scenario():
        monkeypatch.setattr(concurrency, "_slots", asyncio.Semaphore(1))
        monkeypatch.setattr(concurrency, "QUEUE_TIMEOUT", 0.1)
        first = asyncio.create_task(concurrency.heavy(time.sleep, 0.5))
        await asyncio.sleep(0.05)
        with pytest.raises(HTTPException) as e:
            await concurrency.heavy(time.sleep, 0)
        await first
        return e.value
    err = asyncio.run(scenario())
    assert err.status_code == 503 and err.headers["Retry-After"] == "10"


def gif_bytes():
    frames = [Image.new("RGB", (32, 32), c) for c in ("red", "green", "blue")]
    buf = io.BytesIO()
    frames[0].save(buf, format="GIF", save_all=True, append_images=frames[1:])
    return buf.getvalue()


# A5: animated GIF made ffmpeg fail writing one PNG -> 500
def test_animated_gif_uses_first_frame():
    r = client.post("/image/resize", data={"width": 8},
                    files={"file": ("a.gif", gif_bytes(), "image/gif")})
    assert r.status_code == 200
    first = np.asarray(Image.open(io.BytesIO(r.content)).convert("RGB"))
    assert first[..., 0].mean() > 200 and first[..., 1].mean() < 50     # red


def test_animated_gif_chroma_and_battle():
    r = client.post("/image/chroma", files={"file": ("a.gif", gif_bytes(), "image/gif")})
    assert r.status_code == 200
    r = client.post("/battle", data={"target_bytes": 3000},
                    files={"file": ("a.gif", gif_bytes(), "image/gif")})
    assert r.status_code == 200


def test_ffmpeg_errors_are_422_without_internal_details(monkeypatch):
    from app.routes import image

    def boom(*args, **kwargs):
        raise RuntimeError("/data/work/123/input.png: something internal")
    monkeypatch.setattr(image, "ffmpeg", boom)
    r = client.post("/image/resize", data={"width": 4},
                    files={"file": ("x.png", png(8, 8), "image/png")})
    assert r.status_code == 422
    assert "/data" not in r.text


# A7: small input, huge output (upscaling)
def test_resize_output_has_a_pixel_limit():
    r = client.post("/image/resize", data={"width": 8192, "height": 8192},
                    files={"file": ("x.png", png(16, 16), "image/png")})
    assert r.status_code == 413
    r = client.post("/image/resize", data={"width": 8192},        # aspect kept: 8192x8192
                    files={"file": ("x.png", png(16, 16), "image/png")})
    assert r.status_code == 413
    r = client.post("/image/resize", data={"width": 4096, "height": 4096},
                    files={"file": ("x.png", png(16, 16), "image/png")})
    assert r.status_code == 200
