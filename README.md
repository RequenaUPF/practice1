# practice1 - JPEG as a Service

P1 of *Sistemes de Codificació d'Àudio i Vídeo* (UPF, 2026). It is the next chapter of the S1
repo ([s1-build-your-own-jpeg](https://github.com/RequenaUPF/s1-build-your-own-jpeg)): the same
mini-JPEG, colour and JPEG vs JPEG2000 code, now behind a **FastAPI** API, in **two Docker
containers** (API + FFmpeg) launched with **docker compose**, tested, documented and attacked.
S1 docs are kept in [`docs/s1/`](docs/s1/).

| What | Where |
|---|---|
| API (FastAPI) | `app/` |
| S1 logic, split into modules | `services/` |
| Tests (S1 + endpoints + attacks) | `tests/` |
| API image / FFmpeg image | `Dockerfile` / `ffmpeg/Dockerfile`, `ffmpeg/worker.sh` |
| Compose | `compose.yaml` |
| AI usage | `PROMPTS.md`, `AI_REVIEW.md`, `AI_ATTACKS.md` |
| Screenshots and command outputs | `evidence/` |

## Architecture

```mermaid
flowchart LR
    client["Client<br/>curl · browser · /docs"]

    subgraph compose["docker compose"]
        subgraph api["api container (FastAPI, uvicorn, user app)"]
            mw["BodySizeLimit middleware<br/>413 over 20 MB / 1 MB JSON"]
            routes["routes<br/>/health · /color/* · /image/resize · /image/chroma<br/>/jpeg/encode · /battle"]
            heavy["heavy(): thread pool<br/>max 4 at once, else 503"]
            svc["services/<br/>color · jpeg (mini-JPEG) · dwt<br/>metrics · battle · ffmpeg_runner"]
            mw --> routes -- "image, jpeg, battle" --> heavy --> svc
            routes -- "/color/*" --> svc
        end
        vol[("named volume data<br/>/data/work/&lt;request&gt;/  input and output files<br/>/data/jobs/&lt;id&gt;.job · .rc · .log")]
        subgraph ff["ffmpeg service, 2 replicas (user app, read-only fs)"]
            worker["worker.sh<br/>claims *.job by rename, runs ffmpeg"]
        end
    end

    client -- "HTTP :8000" --> mw
    svc -- "writes input + job file,<br/>waits for .rc" --> vol
    worker -- "reads job + input,<br/>writes output, .log, .rc" --> vol
```

`/color/*` and `/jpeg/encode` are pure Python (numpy/scipy) and never touch FFmpeg.
`/image/resize`, `/image/chroma` and `/battle` (encoding, decoding, PSNR and SSIM filters) do
all their ffmpeg work in the FFmpeg container. The API container has no ffmpeg at all
(`evidence/ex5_compose.txt`).

**How the diagram was checked (ex 8).** The AI's first diagram
([`docs/architecture_ai_first_draft.mmd`](docs/architecture_ai_first_draft.mmd)) came from
`compose.yaml` and was wrong in three places, all fixed above:
1. It drew an arrow *API -> FFmpeg*. There is no network call between them (no port, no HTTP):
   they only share the volume. Checked in `services/ffmpeg_runner.py` and `ffmpeg/worker.sh`.
2. It drew one FFmpeg container; `compose.yaml` has `replicas: 2` since ex 10.
3. It sent every endpoint to FFmpeg. `grep -rn "ffmpeg(" app services` shows only the image
   endpoints and `/battle` do; `/jpeg/encode` and `/color/*` are pure Python.

## Run it (from scratch)

Needs **Docker Desktop** (Windows/macOS) or Docker Engine + compose plugin (Linux), and git.

```bash
git clone https://github.com/RequenaUPF/practice1.git
cd practice1
docker compose up --build          # first build: a few minutes
```

Open **http://localhost:8000/docs** (Swagger UI: every endpoint can be tried from there).
Stop with `Ctrl+C`, or `docker compose down` (add `-v` to also delete the volume).

Tests, inside Docker, with coverage (ex 7):

```bash
docker compose run --rm api pytest
```

Without Docker (needs Python 3.10+ and `ffmpeg` in the PATH):

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
uvicorn app.main:app --reload      # API on :8000, ffmpeg runs locally
pytest
python -m scripts.s1_report        # reproduces the S1 numbers
```

## Endpoints and curl examples

Run from the repo root. **On Windows PowerShell write `curl.exe`**, not `curl` (that is an alias
of `Invoke-WebRequest`), and put the JSON in single quotes as shown.

| Method | Path | In | Out |
|---|---|---|---|
| GET | `/health` | - | `{"status": "ok"}` |
| POST | `/color/rgb-to-yuv` | JSON list of `{r,g,b}` (0-255, max 10000) | JSON list of `{y,u,v}` (BT.601 full range) |
| POST | `/color/yuv-to-rgb` | JSON list of `{y,u,v}` | JSON list of `{r,g,b}` |
| POST | `/image/resize` | image + `width`, `height` (-1 = keep aspect), `algorithm` | PNG |
| POST | `/image/chroma` | image + `scheme` (4:4:4, 4:2:2, 4:2:0, 4:1:1) | PNG + header `X-FFV1-Bytes` |
| POST | `/jpeg/encode` | image + `quality` (1-100) | JSON: RLE pairs, estimated bytes, PSNR |
| POST | `/battle` | image + `target_bytes` | JSON: bytes, PSNR, SSIM of JPEG and JPEG2000 |

```bash
curl http://localhost:8000/health
# {"status":"ok"}

curl -X POST http://localhost:8000/color/rgb-to-yuv -H "Content-Type: application/json" \
     -d '{"pixels": [{"r": 255, "g": 0, "b": 0}, {"r": 100, "g": 100, "b": 100}]}'
# {"pixels":[{"y":76,"u":85,"v":255},{"y":100,"u":128,"v":128}]}

curl -X POST http://localhost:8000/image/resize -F file=@images/test_image.png \
     -F width=128 -F algorithm=lanczos -o resized.png

curl -X POST http://localhost:8000/image/chroma -F file=@images/test_image.png \
     -F scheme=4:2:0 -D - -o chroma420.png
# ... x-chroma-scheme: 4:2:0   x-ffv1-bytes: 74399

curl -X POST http://localhost:8000/jpeg/encode -F file=@images/test_image.png -F quality=50
# {"width":512,"height":512,"quality":50,"raw_bytes":262144,"rle_pairs":30346,
#  "estimated_bytes":91038,"compression_ratio":2.88,"psnr_db":31.61}

curl -X POST http://localhost:8000/battle -F file=@images/test_image.png -F target_bytes=12000
# {"target_bytes":12000,"results":{
#   "jpeg":{"codec":"jpeg","q:v":28,"bytes":11939,"psnr_db":27.71,"ssim":0.8364},
#   "jpeg2000":{"codec":"jpeg2000","compression_level":33,"bytes":11750,"psnr_db":28.92,"ssim":0.8715}},
#  "winner_by_psnr":"jpeg2000"}
```

Errors: 400 (not an image / empty), 413 (body over 20 MB, JSON over 1 MB, image over
16 MP, or over 4 MP for `/jpeg/encode` and `/battle`), 422 (invalid parameter, or ffmpeg
could not read the image), 503 (busy, retry after 10 s), 504 (ffmpeg timeout).

## Deliverables per exercise

| Ex | Deliverable | Where |
|---|---|---|
| 1 | `/health` + Dockerfile, `/docs` from the container | `app/main.py`, `Dockerfile`, `evidence/ex1_docs_from_container.png`, `evidence/ex1_container.txt` |
| 2 | FFmpeg container + `docker run ... -version` | `ffmpeg/Dockerfile`, `evidence/ex2_ffmpeg_version.txt` (bonus multi-stage build **not done**) |
| 3 | `app/ services/ tests/`, S1 tests passing | `evidence/ex3_structure_and_tests.txt` |
| 4 | Four endpoints working in `/docs` | `evidence/ex4_*.png` |
| 5 | `docker compose up` + justification | `compose.yaml`, `evidence/ex5_compose.txt`, paragraph below (AI-written, see note) |
| 6 | `/battle` + prompts | `services/battle.py`, `PROMPTS.md`, `evidence/ex6_battle.png` |
| 7 | Coverage >= 70 % in Docker + one wrong AI test | `evidence/ex7_coverage.png` (**94 %**), section below |
| 8 | This README + checked Mermaid diagram | above |
| 9 | Infra review, image size before/after | `AI_REVIEW.md` (API image 2.09 GB -> 809 MB), `evidence/ex9_image_sizes.txt` |
| 10 | Attacks, fixes with commit links | `AI_ATTACKS.md`, `tests/test_attacks.py`, `evidence/attacks/` |

### Ex 5 - Why a shared volume

> **Note:** the statement asks for this paragraph to be written by the student without AI.
> This one was written by Claude (see `PROMPTS.md`).

The two containers have to exchange images anyway, so a shared volume is the most direct
channel: the input and output files are already where both sides need them, and there is no
upload/download step. Adding an HTTP server to the FFmpeg container would mean writing and
securing a second API (and a second Python install) whose only job is to receive the same file
we could just write to disk; a queue (Redis, RabbitMQ) adds a third container for a load of a
few requests per second. With the volume, the FFmpeg container exposes no port at all, the API
image has no ffmpeg, and scaling is `replicas: 2`, because claiming a job is an atomic
`rename`. The cost is latency: the API polls for the result every 20 ms and the worker every
50 ms, which adds tens of milliseconds per ffmpeg call, and both containers must run with the
same UID to read and delete each other's files. For a lab-sized service that trade-off is
worth it.

How it works: the API writes the input to `/data/work/<request>/` and a job file
`/data/jobs/<id>.job` (one ffmpeg argument per line). A loop in the FFmpeg container
(`ffmpeg/worker.sh`) claims it by renaming it to `.running` (atomic, so two workers never take
the same job), runs ffmpeg and writes `<id>.log` and `<id>.rc`. The API waits for `.rc`.
Both containers run as the same UID (10001) so both can read and delete the files.

### Ex 7 - The AI test that was wrong

The AI wrote `test_chroma_444_keeps_gray_image_intact`: upload a gray image to
`/image/chroma` and expect the result to differ by at most 1 from the input ("a gray image has
no chroma to lose"). Two problems:

1. The name says 4:4:4 but the code sent `scheme=4:2:0`. The name promised one thing, the code
   tested another.
2. Fixing it by testing **every** scheme made it fail for 4:1:1 with an error of **2**. Running
   ffmpeg by hand showed that the error is not chroma loss: ffmpeg converts RGB to
   *limited-range* YUV (Y in 16-235), and rounding to 220 levels moves the luma. With
   full-range YUV (`yuvj411p` or `scale=out_range=full`) the error is 0 for every scheme.

Fix: renamed to `test_chroma_does_not_change_a_gray_image`, parametrized over the four schemes,
tolerance 2 with a comment explaining why (`tests/test_api.py`).

## Notes and limitations

* **Numbers vs S1.** Mini-JPEG gives exactly the S1 numbers (30346 RLE pairs, 31.61 dB at
  quality 50; there is a test for it). The JPEG of the battle does not: S1 measured 33.59 dB
  at ~12 KB with ffmpeg 9.0.2 on Windows, the container (ffmpeg 6.1, Ubuntu) gives 27.71 dB
  at 11939 B. Checked with numpy on the same files: the encoder defaults differ between
  versions, the code is the same.
* `/battle` uses binary search instead of S1's exhaustive search (41 s -> 5 s through the
  container), with the same result on the test image (`PROMPTS.md`).
* Ex 2 bonus (compiling FFmpeg in a multi-stage build) not done; it is also what would make
  the FFmpeg image smaller (`AI_REVIEW.md` #10).
* Screenshots were taken from containers built in a Linux machine; on Windows the commands
  above are the same with Docker Desktop.
