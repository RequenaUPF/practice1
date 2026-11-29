# PROMPTS.md

AI policy of P1: AI-assisted, deliver the prompts and what had to be fixed by hand.

## How this practice was made (be honest first)

The whole practice was built by **Claude (Anthropic), working as an agent** in a Linux sandbox
with Docker, starting from the S1 repo. The human prompt was a single request (Catalan):

> "Fes el Lab 2 i entrega'l. Posa-ho tot dins de esta carpeta: `...\Video\Labs\Lab2`.
> Després, un cop ho tinguis tot, vull que ho entreguis."

Claude read the statement (the P1 slides on Aula Global) and broke it into the steps below.
Each step is listed as the instruction it executed, so it can be repeated with any assistant.
The ex 5 justification paragraph was **also** written by Claude, at Marc's explicit request,
even though the statement asks for it to be written without AI. It is marked as such in the
README.

## Prompts / steps

| # | Exercise | Instruction executed |
|---|---|---|
| 1 | 1 | "Create a FastAPI app with GET /health returning {"status": "ok"} and a Dockerfile to run it; check /docs from the container." |
| 2 | 2 | "Create a container whose only job is ffmpeg; show `docker run ... -version`; check it has the S1 ex 1 libraries." |
| 3 | 3 | "Split `first_seminar.py` into `services/` by topic (color, jpeg, dwt, metrics, battle, ffmpeg_runner), move the tests to `tests/`, keep them passing changing only the imports." |
| 4 | 4 | "Add POST /color/rgb-to-yuv (JSON), /image/resize and /image/chroma (image in, PNG out), /jpeg/encode (size + PSNR)." |
| 5 | 5 | "Make the API call the FFmpeg container through a shared volume: job files written by the API, a bash loop in the FFmpeg container that runs them." |
| 6 | 6 | "Expose the S1 JPEG vs JPEG2000 battle as POST /battle: image + target size in, PSNR and SSIM of each codec out." |
| 7 | 6 | "It takes 41 s through the container. Make it faster without changing the result." |
| 8 | 7 | "Generate TestClient tests for every endpoint, run them with `docker compose run api pytest`, coverage >= 70 %." |
| 9 | 8 | "Generate a Mermaid architecture diagram from the code, check it against the real code, write a README a classmate can follow, with curl for every endpoint." |
| 10 | 9 | "Review the Dockerfiles and compose file: image size, root, layer caching, secrets. Measure before/after." |
| 11 | 10 | "Find ways to break the API (huge files, corrupt images, path traversal in the file name, 100 requests at once...), try them for real, fix the ones that work." |

## What had to be fixed (not accepted as first generated)

| Where | Problem in the first version | Fix |
|---|---|---|
| ex 3, `services/battle.py` | Port of S1's exhaustive search: correct but 230 ffmpeg calls | Binary search + check 3 values on each side (step 7). Same winner and same parameters as the exhaustive search on `images/test_image.png` (q:v 28 / 11939 B and compression_level 33 / 11750 B), 41 s -> 5 s |
| ex 5, repo (spotted before committing) | `worker.sh` would get CRLF line endings on a Windows checkout (`core.autocrlf`) and bash in the container would fail with `$'\r': command not found` | `.gitattributes`: `*.sh text eol=lf` |
| ex 6, S1 numbers | S1 README says JPEG 33.59 dB at ~12 KB; the container gives 27.71 dB for 11939 B | Not a bug: checked with numpy PSNR on the same files (27.71 dB). The container runs ffmpeg 6.1 (Ubuntu), S1 used ffmpeg 9.0.2 on Windows: same `-q:v`, different encoder defaults. Documented in the README |

Further fixes found by the tests (ex 7) and by the attacks (ex 10) are in `README.md` (ex 7)
and `AI_ATTACKS.md`.
