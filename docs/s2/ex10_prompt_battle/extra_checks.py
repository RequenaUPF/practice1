"""Ex 10: the checks that the acceptance tests did NOT catch (both AIs passed all 7 of them).

Run from a copy of the repo with the AI's file pasted as app/routes/tracks.py:

    PYTHONPATH=. python3 extra_checks.py

1. formats: 10 kinds of media file, all valid -> should all be 200
2. HLS playlist uploaded as .m3u8 whose only line is a video OUTSIDE the request folder ->
   should be 400 (the prompt says ffprobe may only read files inside job_dir()). 200 means
   ffprobe followed the playlist and read another file of the server.
3. 4 requests at once with ffprobe slowed to 1 s -> ~1 s if the endpoint does not block the
   event loop, ~4 s if it does (P1 attack A6).
"""
import asyncio
import tempfile
import time
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

import app.routes.tracks as tracks
from services.ffmpeg_runner import ffmpeg

LAVFI_V = ["-f", "lavfi", "-i", "testsrc2=size=64x64:rate=5:duration=1"]
LAVFI_A = ["-f", "lavfi", "-i", "sine=duration=1"]
MEDIA = {"webm": LAVFI_V + ["-c:v", "libvpx-vp9"], "mkv": LAVFI_V, "ts": LAVFI_V,
         "mov": LAVFI_V, "ogv": LAVFI_V + ["-c:v", "libtheora"],
         "png": LAVFI_V + ["-frames:v", 1], "ac3": LAVFI_A, "flac": LAVFI_A, "mp3": LAVFI_A,
         "m4a": LAVFI_A + ["-c:a", "aac"]}

app = FastAPI()
app.include_router(tracks.router)
client = TestClient(app)


def main():
    d = Path(tempfile.mkdtemp())
    for ext, args in MEDIA.items():
        ffmpeg(args + [d / ("x." + ext)])
    res = {}
    for ext in MEDIA:
        r = client.post("/tracks", files={"file": ("x." + ext, (d / ("x." + ext)).read_bytes())})
        res[ext] = r.status_code
    print("1. formats:", res)

    outside = d / "outside.mp4"                     # a file the client should never reach
    ffmpeg(LAVFI_V + LAVFI_A + ["-shortest", outside])
    pl = ("#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXTINF:1,\n%s\n#EXT-X-ENDLIST\n" % outside)
    r = client.post("/tracks", files={"file": ("evil.m3u8", pl.encode())})
    print("2. playlist pointing outside job_dir ->", r.status_code, r.text[:100])

    real = tracks.ffprobe

    def slow(*a, **k):
        time.sleep(1)
        return real(*a, **k)

    tracks.ffprobe = slow
    data = outside.read_bytes()

    async def burst():
        tr = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=tr, base_url="http://x") as c:
            t0 = time.perf_counter()
            await asyncio.gather(*[c.post("/tracks", files={"file": ("a.mp4", data)})
                                   for _ in range(4)])
            return time.perf_counter() - t0

    print("3. 4 concurrent requests, ffprobe = 1 s: %.2f s" % asyncio.run(burst()))
    tracks.ffprobe = real


if __name__ == "__main__":
    main()
