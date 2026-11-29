# AI as attacker (ex 10)

## Prompt

> "You are a pentester. Here is a FastAPI service (code attached) that receives images, runs
> ffmpeg in another container through a shared volume and does pure-Python DCT work. List
> concrete ways to break it: huge files, corrupt images, `../../etc/passwd` as a file name,
> 100 requests at once, decompression bombs, ffmpeg-specific tricks, argument injection."

Every attack was run **for real** against `docker compose up` (API + 2 ffmpeg workers after
the fixes, 1 before), with a script that measures status code, time and peak memory of each
container (cgroup `memory.max_usage_in_bytes`). Each fix has a regression test in
`tests/test_attacks.py`.

Commit links: `https://github.com/RequenaUPF/practice1/commit/<hash>`.

## Results

| # | Attack | Did it work? | Fix |
|---|---|---|---|
| A1 | **300 MB upload** (random bytes) to `/jpeg/encode` | **Yes.** Answered 400 "not a valid image", but only after reading everything: API memory 85 MiB -> **960 MiB**. A 1 GB upload kills the container | Body limit before reading: 413 if `Content-Length` > 20 MB, and the bytes are also counted as they arrive (chunked uploads with no length). [6c99935](https://github.com/RequenaUPF/practice1/commit/6c999353b5bda6abae10dbf104591354c5d0c473) |
| A2 | **Decompression bomb**: 140 KB PNG of 12000x12000 (144 MP) to `/jpeg/encode` | **Yes, the worst one.** PIL accepts it (its hard limit is 178 MP), mini-JPEG loops over 2.25 M blocks: client timed out at 90 s and the API kept working on it ~2 min. During that time **every other request, even `/health`, waited** (`/health` took 38.9 s) | Pixel limit read from the header, before decoding: 16 MP for ffmpeg endpoints, 4 MP for the pure-Python ones (`/jpeg/encode`, `/battle`; ~6 s worst case). 413 in 5 ms. [88b457c](https://github.com/RequenaUPF/practice1/commit/88b457c52fda118c8eb3b6e330b6ecee8b711af3) |
| A2b | Same with 30000x30000 (900 MP) | No: over PIL's own limit, 400 | - |
| A3 | Truncated PNG (first half of the file) | No: `Image.verify()` rejects it, 400 | - |
| A4 | File name `../../../../etc/passwd` | No: the name is never used, the file is always saved as `/data/work/<uuid>/input.png`. Checked that `/etc/passwd` and `/data/work` are untouched | - (regression test added) |
| A5 | **Animated GIF** (3 frames) to `/image/resize` | **Yes: 500 Internal Server Error.** ffmpeg tried to write 3 frames into one PNG (`Error muxing a packet`) | `-frames:v 1` everywhere; and any ffmpeg failure is now a 422 "ffmpeg could not process this image" without internal paths in the answer. [054faa7](https://github.com/RequenaUPF/practice1/commit/054faa75cb200582e1820571d2d8aba83c36c587) |
| A6 | **100 requests at once** (`/image/resize`) and 20 `/battle` at once | **Yes.** The endpoints were `async def` but did blocking work (ffmpeg wait, numpy), so they **blocked the event loop**: requests ran one by one. 100 resizes: 12.3 s. 20 battles: last answer after 96 s. One battle made `/health` wait 4.4 s | Blocking work moved to a thread pool, max 4 heavy requests at once (503 + `Retry-After` if no slot in 30 s), 2 ffmpeg workers sharing the queue (`rename` makes claiming a job atomic). After: `/health` during a battle **0.0 s**, 100 resizes **4.9 s**, 20 battles: 16 x 200 and 4 x 503 at 31 s instead of waiting 96 s. [38ab6a6](https://github.com/RequenaUPF/practice1/commit/38ab6a67f4d76deec705ab642ab5624042874c5e) |
| A7 | **Upscaling**: 2500x2500 noise (18 MB, allowed) resized to 8192x8192 | **Partly.** It worked (200, 2.7 s) but the ffmpeg container used **498 MiB** for one request; 4 at once = 2 GB | The output size has the same pixel limit (413). Plus a 1 GB memory limit per container in `compose.yaml`: a bad request now kills a container (restarted automatically), not the host. [a6e16ad](https://github.com/RequenaUPF/practice1/commit/a6e16ad16123f081ef3a6c17849e315ce88c9c8f) |
| A8 | 57 MB JSON (3 M pixels) to `/color/rgb-to-yuv` | **Yes.** `max_length=10000` rejects it with 422, but only after parsing it: **19 s and 1.4 GB** | Same middleware as A1: 1 MB limit for JSON bodies, 413 in 0.15 s. [6c99935](https://github.com/RequenaUPF/practice1/commit/6c999353b5bda6abae10dbf104591354c5d0c473) |
| A9 | Filter injection: `algorithm=bicubic,drawtext=...` | No: `algorithm` is an Enum and width/height are ints, 422. No user string ever reaches the ffmpeg command line | - |
| A10 | HLS playlist with `file:///etc/passwd` uploaded as an "image" (classic ffmpeg local-file-read trick) | No: PIL does not recognise it as an image, 400 before ffmpeg sees it | - (an extra layer would be forcing the input demuxer, e.g. `-f image2`) |

## Best attack

**A2, the decompression bomb.** A 140 KB file, under every size limit, froze the whole API for
about two minutes for every user. It combined two bugs: no pixel limit, and CPU work inside an
`async` endpoint (A6). Both are fixed and covered by tests.
