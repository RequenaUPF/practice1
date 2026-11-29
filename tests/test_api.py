"""Endpoint tests with FastAPI's TestClient (ex 7).

Locally they run ffmpeg as a subprocess; inside docker compose (`docker compose run api pytest`)
FFMPEG_MODE=volume, so every ffmpeg call really goes through the FFmpeg container.
"""
import io
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app

client = TestClient(app)
IMG = Path(__file__).resolve().parents[1] / "images" / "test_image.png"


def png_bytes(w=64, h=48, color=True):
    """Small synthetic test image (gradient + noise), as PNG bytes."""
    rng = np.random.default_rng(1)
    yy, xx = np.mgrid[0:h, 0:w]
    base = (xx * 255 / w).astype(np.uint8)
    if color:
        arr = np.stack([base, (yy * 255 / h).astype(np.uint8),
                        rng.integers(0, 256, (h, w), dtype=np.uint8)], axis=-1)
    else:
        arr = base
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG")
    return buf.getvalue()


def upload(data, name="img.png"):
    return {"file": (name, data, "image/png")}


# ---------------------------------------------------------------- /health
def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_docs_and_openapi_are_served():
    assert client.get("/docs").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    for p in ("/health", "/color/rgb-to-yuv", "/image/resize", "/image/chroma",
              "/jpeg/encode", "/battle"):
        assert p in paths


# ---------------------------------------------------------------- /color
def test_rgb_to_yuv_known_values():
    r = client.post("/color/rgb-to-yuv", json={"pixels": [
        {"r": 255, "g": 255, "b": 255}, {"r": 0, "g": 0, "b": 0}, {"r": 255, "g": 0, "b": 0}]})
    assert r.status_code == 200
    px = r.json()["pixels"]
    assert px[0] == {"y": 255, "u": 128, "v": 128}
    assert px[1] == {"y": 0, "u": 128, "v": 128}
    assert px[2] == {"y": 76, "u": 85, "v": 255}


def test_rgb_yuv_roundtrip_through_the_api():
    pixels = [{"r": 10, "g": 200, "b": 30}, {"r": 120, "g": 60, "b": 250}]
    yuv = client.post("/color/rgb-to-yuv", json={"pixels": pixels}).json()
    back = client.post("/color/yuv-to-rgb", json=yuv).json()["pixels"]
    for a, b in zip(pixels, back):
        assert all(abs(a[k] - b[k]) <= 2 for k in "rgb")


@pytest.mark.parametrize("body", [
    {"pixels": [{"r": 256, "g": 0, "b": 0}]},       # out of range
    {"pixels": [{"r": -1, "g": 0, "b": 0}]},
    {"pixels": [{"r": 1, "g": 2}]},                  # missing field
    {"pixels": []},                                  # empty
    {"r": 1, "g": 2, "b": 3},                        # wrong shape
])
def test_rgb_to_yuv_rejects_bad_input(body):
    assert client.post("/color/rgb-to-yuv", json=body).status_code == 422


# ---------------------------------------------------------------- /image/resize
def test_resize_keeps_aspect_ratio():
    r = client.post("/image/resize", files=upload(png_bytes(64, 48)), data={"width": 32})
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    assert Image.open(io.BytesIO(r.content)).size == (32, 24)


@pytest.mark.parametrize("algorithm", ["bicubic", "bilinear", "neighbor", "lanczos"])
def test_resize_every_algorithm(algorithm):
    r = client.post("/image/resize", files=upload(png_bytes()),
                    data={"width": 16, "height": 16, "algorithm": algorithm})
    assert r.status_code == 200
    assert Image.open(io.BytesIO(r.content)).size == (16, 16)


def test_resize_rejects_bad_parameters():
    assert client.post("/image/resize", files=upload(png_bytes()),
                       data={"width": 0}).status_code == 422
    assert client.post("/image/resize", files=upload(png_bytes()),
                       data={"width": 10, "algorithm": "magic"}).status_code == 422


def test_resize_rejects_non_image():
    r = client.post("/image/resize", files=upload(b"definitely not a png"), data={"width": 10})
    assert r.status_code == 400


def test_resize_rejects_empty_file():
    r = client.post("/image/resize", files=upload(b""), data={"width": 10})
    assert r.status_code == 400


# ---------------------------------------------------------------- /image/chroma
def test_chroma_420_is_smaller_than_444():
    sizes = {}
    for scheme in ("4:4:4", "4:2:2", "4:2:0"):
        r = client.post("/image/chroma", files=upload(png_bytes()), data={"scheme": scheme})
        assert r.status_code == 200
        assert r.headers["x-chroma-scheme"] == scheme
        assert Image.open(io.BytesIO(r.content)).size == (64, 48)
        sizes[scheme] = int(r.headers["x-ffv1-bytes"])
    assert sizes["4:2:0"] < sizes["4:2:2"] < sizes["4:4:4"]


# Fixed (see README, ex 7). AI version: test_chroma_444_keeps_gray_image_intact, which sent
# scheme 4:2:0 (name and code disagreed) and assumed an error <= 1. Testing every scheme showed
# 4:1:1 gives 2: not chroma loss but ffmpeg's limited-range YUV (16-235) rounding the luma.
@pytest.mark.parametrize("scheme", ["4:4:4", "4:2:2", "4:2:0", "4:1:1"])
def test_chroma_does_not_change_a_gray_image(scheme):
    gray = png_bytes(color=False)
    r = client.post("/image/chroma", files=upload(gray), data={"scheme": scheme})
    out = np.asarray(Image.open(io.BytesIO(r.content)).convert("L")).astype(int)
    ref = np.asarray(Image.open(io.BytesIO(gray)).convert("L")).astype(int)
    # no chroma to lose in a gray image; only luma rounding of limited-range YUV remains
    assert np.abs(out - ref).max() <= 2


def test_chroma_rejects_unknown_scheme():
    r = client.post("/image/chroma", files=upload(png_bytes()), data={"scheme": "4:3:1"})
    assert r.status_code == 422


# ---------------------------------------------------------------- /jpeg/encode
def test_jpeg_encode_fields_and_values():
    r = client.post("/jpeg/encode", files=upload(png_bytes(70, 50)), data={"quality": 50})
    assert r.status_code == 200
    j = r.json()
    assert (j["width"], j["height"], j["quality"]) == (70, 50, 50)
    assert j["raw_bytes"] == 70 * 50
    assert j["estimated_bytes"] == 3 * j["rle_pairs"]
    assert j["psnr_db"] > 20


def test_jpeg_encode_quality_tradeoff():
    res = {q: client.post("/jpeg/encode", files=upload(png_bytes()),
                          data={"quality": q}).json() for q in (10, 90)}
    assert res[10]["rle_pairs"] < res[90]["rle_pairs"]
    assert res[10]["psnr_db"] < res[90]["psnr_db"]


def test_jpeg_encode_same_numbers_as_s1():
    """S1 README, ex 8: test_image.png at quality 50 -> 30346 RLE pairs, 31.61 dB."""
    r = client.post("/jpeg/encode", files=upload(IMG.read_bytes()), data={"quality": 50})
    assert r.json()["rle_pairs"] == 30346
    assert r.json()["psnr_db"] == pytest.approx(31.61, abs=0.01)


@pytest.mark.parametrize("q", [0, 101, -3])
def test_jpeg_encode_rejects_bad_quality(q):
    r = client.post("/jpeg/encode", files=upload(png_bytes()), data={"quality": q})
    assert r.status_code == 422


# ---------------------------------------------------------------- /battle
def test_battle_returns_both_codecs_under_target():
    target = 4000
    r = client.post("/battle", files=upload(png_bytes(128, 128)),
                    data={"target_bytes": target})
    assert r.status_code == 200
    j = r.json()
    assert j["target_bytes"] == target
    for codec in ("jpeg", "jpeg2000"):
        res = j["results"][codec]
        assert res["bytes"] <= target
        assert res["psnr_db"] > 0
        assert 0 < res["ssim"] <= 1
    assert j["winner_by_psnr"] in ("jpeg", "jpeg2000")


def test_battle_target_too_small_for_jpeg():
    r = client.post("/battle", files=upload(png_bytes(128, 128)), data={"target_bytes": 500})
    assert r.status_code == 200
    assert "error" in r.json()["results"]["jpeg"]
    assert r.json()["winner_by_psnr"] is None


def test_battle_rejects_bad_target():
    r = client.post("/battle", files=upload(png_bytes()), data={"target_bytes": 10})
    assert r.status_code == 422
