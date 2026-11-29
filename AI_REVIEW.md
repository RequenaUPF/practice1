# AI review of the infrastructure (ex 9)

The S1 code review is in [`docs/s1/AI_REVIEW.md`](docs/s1/AI_REVIEW.md).

## Prompt

> "Review these files as a DevOps reviewer: `Dockerfile`, `ffmpeg/Dockerfile`, `compose.yaml`,
> `ffmpeg/worker.sh`. Check image size, running as root, layer caching, secrets, healthchecks
> and anything else that would not pass a production review. One suggestion per line."

(The reviewer was Claude, the same assistant that wrote the files: see `PROMPTS.md`. Each
suggestion was checked by building, running and measuring, not accepted on trust.)

## Image size (`docker images`)

| Image | Before (commit `bd1c0fc`) | After | Change |
|---|---|---|---|
| `practice1-api` | 2.09 GB disk / 608 MB content | **809 MB disk / 208 MB content** | -61 % / -66 % |
| `practice1-ffmpeg` | 1.22 GB / 393 MB | 1.22 GB / 393 MB | 0 (see #10) |

"Content" is the compressed size (what is downloaded/pushed). Measured with Docker 29 in a Linux
build machine; the base image there was built locally from the Ubuntu 24.04 archive, so the
absolute numbers on another machine can differ by some MB. The ratio is what matters.

Rebuild after changing one line of `app/`: **45 s before** (pip reinstalled every package)
-> **0.5 s after** (all dependency layers cached).

## Suggestions

| # | Suggestion | Decision | Why |
|---|---|---|---|
| 1 | API: `apt-get install` without `--no-install-recommends` pulls gcc, build tools, perl... (966 MB layer) | Accepted | Biggest single win. Python wheels for numpy/scipy are precompiled, nothing needs a compiler |
| 2 | API: multi-stage build; create the venv in a builder stage and copy only `/venv` | Accepted | The runtime has no pip, no `python3-venv`, no pip cache. Venv layer 410 MB -> 327 MB, apt layer 966 MB -> 173 MB |
| 3 | `COPY . .` before `pip install` breaks layer caching | Accepted | Copy `requirements*.txt` first. See rebuild time above |
| 4 | No `.dockerignore`: `.git`, `evidence/`, docs and any future `.env` go into the image | Accepted | Also closes the "secrets" point: there are no secrets today, but a `.env` would have been copied by `COPY . .` |
| 5 | Both containers run as root | Accepted | User `app` with **the same UID (10001) in both images**, and `/data` created and owned by it. Without the same UID the API could not delete the files the worker writes in the shared volume |
| 6 | Remove pytest/pytest-cov/httpx from the production image | **Rejected** | Ex 7 requires `docker compose run api pytest`, so the `api` image must have them. Measured cost: 8.8 MB of 312 MB in `/venv` (3 %). A separate test image would double the builds for 3 % |
| 7 | Pin dependency versions | Accepted | `requirements*.txt` now use `==` with the versions tested in the container. Before, a new numpy/scipy release could change results (it already happened with ffmpeg versions in S1) |
| 8 | Use `python:3.12-slim` instead of `ubuntu:24.04` + python | Rejected | Both images share the same `ubuntu:24.04` base layer, so it is downloaded and stored once. slim would also be Debian, and the FFmpeg container would still be Ubuntu |
| 9 | Use `alpine` for the FFmpeg image to make it smaller | Rejected | Alpine's ffmpeg is a different build (musl, other flags): I would have to re-check the S1 ex 1 libraries (x264, x265, aom, svtav1, openjpeg). Ubuntu's package has all of them, verified in `evidence/ex2_ffmpeg_version.txt` |
| 10 | FFmpeg image is 1.22 GB because the distro ffmpeg depends on SDL, X11, PulseAudio, OpenGL... | Rejected for now | Already `--no-install-recommends`. The real fix is compiling a minimal ffmpeg in a multi-stage build, which is exactly the ex 2 bonus; not done |
| 11 | Add a `HEALTHCHECK` | Accepted (API) | `docker compose ps` shows `healthy`. Not for the worker: it has no port, "process alive" is already what Docker checks |
| 12 | `read_only: true` for both containers | Partly accepted | FFmpeg container: yes, it only writes in `/data`. API: no, `docker compose run api pytest` writes `.coverage` and `.pytest_cache` in `/code`, so it would break ex 7 |
| 13 | `restart: unless-stopped` in compose | Accepted | A crash of the worker would otherwise leave every request waiting until its timeout |
| 14 | Pin the base image by digest (`ubuntu:24.04@sha256:...`) | Rejected | Reproducible, but then security updates of the base never arrive unless someone edits the digest by hand. For a lab, the tag is the better trade-off |
| 15 | Mount `/var/run/docker.sock` in the API so it can `docker exec` ffmpeg | Rejected | That gives the API (and anyone who breaks it) root on the host. The shared volume does the same job without that risk |
