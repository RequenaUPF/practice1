# AI_CONTEXT.md

Context for AI coding agents working on this repo. Read it before changing anything.
`CLAUDE.md` and `AGENTS.md` only point here. (This file is itself the deliverable of S2 ex 1;
a new endpoint is **not** "ex 1": only label code with an exercise number when told to.)

## What this is

University lab (UPF, *Sistemes de Codificació d'Àudio i Vídeo*, 2026). A **FastAPI** API that
wraps image and video coding experiments:

- **S1/P1** (done, do not break): mini-JPEG, colour conversion, JPEG vs JPEG2000 "battle".
- **S2** (MPEG-4 lab): `/video/*` endpoints on Big Buck Bunny (resolution, chroma subsampling,
  ffprobe info, 4-track MP4, track counter, motion vectors, YUV histogram, GOP explorer).

## Architecture

Two containers (`compose.yaml`), no network call between them:

```
client --HTTP:8000--> api (FastAPI, no ffmpeg installed)
                       |  writes /data/jobs/<id>.job, waits for <id>.rc
                       v
                 named volume /data  <-- ffmpeg service, 2 replicas, ffmpeg/worker.sh
                 bind ./videos -> /videos (read-only, both containers)
```

| Folder | Role | Rule |
|---|---|---|
| `app/routes/` | HTTP layer: validate input, call a service, build the response | no ffmpeg arguments here |
| `services/` | the logic: build ffmpeg/ffprobe arguments, parse output, maths | **no FastAPI imports** |
| `app/videos.py` | video input (`file` upload or `source` name in `videos/`), file responses | |
| `app/uploads.py` | image input (P1) | |
| `app/limits.py` | 413 before reading the body: 20 MB images, 200 MB `/video/*`, 1 MB JSON | |
| `app/concurrency.py` | `heavy(fn, *args)`: blocking work in a thread, max 4 at once, else 503 | |
| `tests/` | pytest + FastAPI `TestClient` | |
| `videos/` | Big Buck Bunny and outputs, **never committed** | |

## How to call FFmpeg (most important rule)

**Never** use `subprocess` for ffmpeg/ffprobe and never assume ffmpeg is installed in the API
container (it is not). Always go through `services/ffmpeg_runner.py`:

```python
from services.ffmpeg_runner import ffmpeg, ffprobe

ffmpeg(["-i", src, "-vf", "scale=640:-2", dst], timeout=600)   # returns stderr
data = ffprobe(["-show_streams", src])                          # returns parsed JSON
```

- `FFMPEG_MODE=local` (default, dev and tests on your machine): subprocess.
- `FFMPEG_MODE=volume` (compose): the job is written to the shared volume and run by
  `ffmpeg/worker.sh` in the FFmpeg container. So **every file ffmpeg reads or writes must be
  inside `DATA_DIR` (a request folder) or `VIDEOS_DIR`**. Never `/tmp` or the repo folder.
- `ffmpeg()` already adds `-nostdin -y -hide_banner`; `ffprobe()` adds `-v error -of json`.
- Video jobs: pass `timeout=services.video.TIMEOUT` (600 s, same as `JOB_TIMEOUT`).
- Errors: ffmpeg failure -> `RuntimeError` -> 422 (handler in `app/main.py`); timeout -> 504.

## Pattern of a video endpoint

```python
@router.post("/thing", response_class=Response, responses=MP4)
async def thing(file: UploadFile | None = _file(), source: str | None = _source(),
                start: float = _start(), duration: float | None = _duration()):
    """Ex N: one line saying what it does. Docstring = Swagger description."""
    with output_dir() as d:                          # request folder in DATA_DIR
        src = await get_video(d, file, source)       # upload or videos/<source>, validated
        out = d / "thing.mp4"
        await heavy(video.thing, src, out, start, duration)   # logic in services/video.py
    return send_file(out, d)                         # deletes the folder after sending
```

- JSON endpoints use `with job_dir() as d:` and return a dict.
- Input video: always `get_video()` (never trust the client file name; it checks with ffprobe,
  max 3840x2160 and 15 min).
- Parameters as `Form(...)` with `ge`/`le` limits; enums for fixed choices; H.264 4:2:0 needs
  even sizes (`_check_even`).
- Re-encodes: `services.video.X264` (`libx264 -preset veryfast`) + `-crf`, `-pix_fmt yuv420p`,
  `-movflags +faststart`. Trims: `trim_args(start, duration)` before `-i`.

## Conventions

- Python 3.10+, PEP8 with max line length **100** (`pycodestyle app services tests scripts`).
- Comments explain *why*; every endpoint docstring starts with the exercise ("Ex 7: ...").
- Copied code: cite the source in a comment (course rule).
- English in code and docs.
- Commits: one per exercise or fix, message starts with `Ex<N>:` or a short scope.
- No videos in git (`.gitignore`); evidence = screenshots, JSON, text, small GIFs in
  `evidence/s2/`.
- Every exercise documents its prompts / agent log and how it was verified in `PROMPTS.md`.

## How to test

```bash
pip install -r requirements-dev.txt
pytest                                   # local mode, ~30 s, coverage report
docker compose run --rm api pytest       # through the FFmpeg container (volume mode)
pycodestyle app services tests scripts
```

- Video tests make their own 4 s synthetic video (`testsrc2` + sine) with the `sample` and
  `library` fixtures in `tests/test_video.py`; they never need Big Buck Bunny.
- Check results by probing the output (`video.video_info(video.probe(path))`), not only the
  status code (P1 lesson: coverage is not correctness).
- A new endpoint needs: tests (happy path + at least one 4xx), a line in the README endpoint
  table, a curl example, and its entry in `PROMPTS.md`.

## Known traps (found in this repo)

- `codecview=block=1` draws nothing unless the input has `-export_side_data +venc_params`;
  `-debug vis_mb_type` no longer exists in FFmpeg.
- x264 adds +6 to the chroma QP in 4:4:4, so equal CRF is not equal chroma quality.
- `scale=W:-1` can give an odd height: use `-2`.
- `-ss` before `-i` + re-encode = fast and frame-accurate; with `-c copy` the cut snaps to a
  keyframe.
- Windows checkout: `*.sh` must stay LF (`.gitattributes`), or the worker fails in Docker.
