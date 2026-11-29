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
