# PROMPTS.md

AI policy of P1: AI-assisted; deliver the prompts and what had to be fixed by hand.

## How this practice was made

The practice was built by **Claude (Anthropic), working as an agent** in a Linux sandbox with
Docker, starting from the S1 repo. Marc's request was one message (Catalan):

> "Fes el Lab 2 i entrega'l. Posa-ho tot dins de esta carpeta: `...\Video\Labs\Lab2`. 
> Fes-me preguntes a cada exercici per poder explicar-te que crec que s'ha de fer, corregeix-me i implementa-ho.
> Després, un cop ho tinguis tot, vull que ho entreguis."

Claude read the statement (the P1 slides on Aula Global), split it into the steps below and
executed them. Each step is written as the instruction Claude executed, so it can be repeated
with any assistant.

On **2026-11-29** Marc went through the ten exercises in a question-and-answer session with
Claude (one question per exercise). Under each exercise you can find:

- **Marc's answer**: what he said, translated from Catalan and shortened, **not edited**.
- **Correction**: what Claude fixed or added. Several of Marc's answers were incomplete or
  mixed up two exercises, and he asked Claude to fill the gaps (ex 7, 9, 10 and part of 6, 8).
- **Final answer**: the simple version, written by Claude from Marc's ideas.

The ex 5 paragraph (README) follows the same scheme: idea by Marc, wording corrected by Claude.
The statement asks for that paragraph to be written without AI; this one was not entirely.

---

## Ex 1 - FastAPI + Dockerfile

- **Starting point:** nothing; S1 was only a script.
- **Instruction executed:** "Create a FastAPI app with GET /health returning
  {"status": "ok"} and a Dockerfile to run it; check /docs from the container."
- **Marc's answer** (what should a healthcheck check, and what goes in the Dockerfile): check
  that everything is ok; put the code in the Dockerfile so it can run on any system.
- **Correction:** the Dockerfile does not contain "the code", it describes how to build an
  image with the code and its dependencies (that is what makes it portable). The healthcheck
  is a separate thing: `HEALTHCHECK` in the Dockerfile calls `/health` every 30 s. Our `/health`
  only proves the API process answers HTTP; it does **not** check the FFmpeg container or the
  volume. A better one would also check that `/data` is writable and that a worker is alive.
- **Final answer:** the Dockerfile packs the app and its libraries in an image that runs the
  same on any machine. `/health` tells Docker "the API answers"; it does not prove the whole
  system works.

## Ex 2 - FFmpeg container

- **Instruction executed:** "Create a container whose only job is ffmpeg; show
  `docker run ... -version`; check it has the S1 ex 1 libraries (x264, x265, aom, svtav1,
  openjpeg)."
- **Marc's answer** (why a separate container): the encoder is one thing and the API is
  another and they connect; the API talks to other services, ffmpeg is code that works locally
  on its own task.
- **Correction:** right idea. More precise: each container has one job (API = HTTP, FFmpeg =
  encoding). Advantages: the API image has no ffmpeg (smaller), FFmpeg can be scaled or
  restarted alone, and a crash or a bad file in ffmpeg does not take the API down. Drawback:
  they have to communicate, which adds complexity and a little latency (see ex 5).
- **Final answer:** separate containers = each does one thing and can fail or scale
  independently; the price is having to connect them.
- Bonus (compiling a minimal ffmpeg in a multi-stage build): **not done**.

## Ex 3 - `app/`, `services/`, `tests/`

- **Instruction executed:** "Split `first_seminar.py` into `services/` by topic (color, jpeg,
  dwt, metrics, battle, ffmpeg_runner), move the tests to `tests/`, keep them passing changing
  only the imports."
- **Marc's answer** (criterion for routes vs services): routes are the functionalities;
  services orchestrate the data and give it to the client and to other tools.
- **Correction:** this is reversed. `app/routes/` is the HTTP layer: receive the request,
  validate it, call a service, return the response. `services/` is the logic (colour
  conversions, DCT, JPEG, PSNR...), with no FastAPI inside, so it can be tested without a
  server. Hard case: saving and validating the uploaded file (`app/uploads.py`). It is neither
  maths nor an endpoint; it stayed in `app/` because it works with the HTTP upload.
- **Final answer:** routes = talk to the client; services = do the work and know nothing about HTTP.

## Ex 4 - Four endpoints

- **Instruction executed:** "Add POST /color/rgb-to-yuv (JSON), /image/resize and
  /image/chroma (image in, PNG out), /jpeg/encode (size + PSNR)."
- **Marc's answer** (why 4:2:0 is smaller): it takes less, because of resolution.
- **Correction:** correct, but it is the resolution of the *colour* channels only. 4:2:0 keeps
  Y at full size and U and V at half width and half height, so 1.5 samples per pixel instead
  of 3: about half the data. What is lost: colour detail (sharp colour edges bleed); brightness
  detail is kept.
- **Final answer:** 4:2:0 stores the colour at a quarter of the samples, so the file is about
  half the size and the colour edges are blurrier.

## Ex 5 - Shared volume

- **Instruction executed:** "Make the API call the FFmpeg container through a shared volume:
  job files written by the API, a bash loop in the FFmpeg container that runs them."
- **Marc's answer:** they share a volume because the API has to read what ffmpeg produced;
  ffmpeg is only the algorithm that encodes, but the API must be able to read everything it
  did, so there is a volume both can reach while they stay independent. "Correct me if I am
  wrong and use the corrected text."
- **Correction:** the idea is right. Missing: why a volume and not other options (HTTP server
  in the FFmpeg container, queue) and what it costs (polling latency). Fixed in the README.
- **Final answer:** README, section "Ex 5" (idea by Marc, wording by Claude).
- **Fixed on the way:** `worker.sh` would get CRLF line endings on a Windows checkout and bash
  in the container would fail with `$'\r': command not found` -> `.gitattributes`:
  `*.sh text eol=lf`.

## Ex 6 - `/battle`

- **Instruction executed:** "Expose the S1 JPEG vs JPEG2000 battle as POST /battle: image +
  target size in, PSNR and SSIM of each codec out." Then: "It takes 41 s through the
  container. Make it faster without changing the result."
- **Problem:** the port of S1's exhaustive search made ~230 ffmpeg calls. Fixed with binary
  search plus checking 3 values at each side. Same winner and same parameters on
  `images/test_image.png` (q:v 28 / 11939 B; compression_level 33 / 11750 B). 41 s -> 5 s.
- **Another discrepancy checked:** the S1 README says JPEG 33.59 dB at ~12 KB, the container
  gives 27.71 dB for 11939 B. Not a bug: same files measured with numpy give 27.71 dB; the
  container has ffmpeg 6.1 and S1 used 9.0.2 on Windows (different encoder defaults).
- **Marc's answer** (why binary search works): it works like a tree; exhaustive search tries
  all options and compares them, binary search chooses the best branch each time until it
  reaches the leaf, so it is faster. He did not know the rest.
- **Correction:** it is not exactly a tree: each step halves the interval of parameter values
  (about log2(N) tries instead of N). It only works if quality and file size move together:
  higher quality -> bigger file (monotonic). Real encoders are almost, but not exactly,
  monotonic; that is why 3 neighbours on each side are also checked.
- **Final answer:** exhaustive = try all and compare; binary = discard half of the options
  each step. It needs "more quality = bigger file", and the neighbour check covers the cases
  where that is not exactly true.

## Ex 7 - Tests and coverage

- **Instruction executed:** "Generate TestClient tests for every endpoint, run them with
  `docker compose run api pytest`, coverage >= 70 %." Result: 94 %.
- **Wrong AI test:** see README, "Ex 7 - The AI test that was wrong"
  (`test_chroma_444_keeps_gray_image_intact`: wrong name and wrong tolerance).
- **Marc's answer** (what 94 % does not prove): "no idea", asked Claude for the right answer.
- **Correction / final answer (by Claude):** coverage only says which lines were *executed*
  during the tests, not that the result was checked. A test that calls `/battle` and only
  asserts `status == 200` gives coverage without detecting a wrong PSNR. A real case from this
  practice: the chroma test passed through the code but its expected value was wrong, and only
  looking at the numbers showed it.

## Ex 8 - README and architecture diagram

- **Instruction executed:** "Generate a Mermaid architecture diagram from the code, check it
  against the real code, write a README a classmate can follow, with curl for every endpoint."
- **Problem:** the AI's first diagram (`docs/architecture_ai_first_draft.mmd`, kept on purpose)
  had three errors: an API -> FFmpeg arrow that does not exist (they only share a volume), one
  FFmpeg container instead of two replicas, and every endpoint going to FFmpeg when
  `/color/*` and `/jpeg/encode` are pure Python.
- **Marc's answer** (how to detect errors in a diagram): check that the containers or
  packages really connect to each other; he did not know what else to add.
- **Correction:** that is the right start. Method: take each box and each arrow and look for
  it in the real files (`compose.yaml` for services, volumes, ports and replicas; the code for
  who calls whom). Typical AI errors: invented connections, wrong direction, missing volumes,
  outdated counts.
- **Final answer:** do not trust the drawing; check each arrow against `compose.yaml` and the code.

## Ex 9 - Infrastructure review

- **Instruction executed:** "Review the Dockerfiles and compose file: image size, root, layer
  caching, secrets. Measure before/after." Result in `AI_REVIEW.md`: API image 2.09 GB ->
  809 MB; rebuild after a code change 45 s -> 0.5 s.
- **Marc's answer** (two causes of the reduction): he mixed it up with ex 6 (binary search) and
  said `docker history` shows the history of runs.
- **Correction:** the real causes: `--no-install-recommends` (apt layer 966 MB -> 173 MB) and
  a multi-stage build that leaves pip and build tools out of the final image (venv layer
  410 -> 327 MB). `docker history <image>` does not show runs: it lists the **layers** of the
  image, one per Dockerfile instruction, with size and command; so you can see which line
  makes the image big.
- **Final answer:** the image shrank because it no longer installs unneeded packages and
  because the final image only copies the built venv. `docker history` shows which layer
  weighs the most.

## Ex 10 - Attacks

- **Instruction executed:** "Find ways to break the API (huge files, corrupt images, path
  traversal in the file name, 100 requests at once...), try them for real, fix the ones that
  work." Result in `AI_ATTACKS.md`: 10 attacks, 5 worked and were fixed (commit links there).
- **Marc's answer** (first attack): he has no cybersecurity background; he would send many
  requests at once to see if the encoder saturates.
- **Correction:** that was attack A6 and it did work: the endpoints blocked the server, 100
  resizes took 12.3 s and one battle made `/health` wait 4.4 s. Fixed with a thread pool and a
  limit of 4 heavy requests (503 when full). The most dangerous in production was A2, the
  decompression bomb: a 140 KB PNG that claims 12000x12000 pixels froze the API (even
  `/health` waited 38.9 s). It is dangerous because it is cheap for the attacker and expensive
  for the server.
- **Final answer:** first test = many requests at once (it worked). Most dangerous = a small
  file that makes the server work for minutes, fixed by checking the size in the header
  before decoding.

---

## Fixes found by testing and by attacks (summary)

| Where | Problem | Fix |
|---|---|---|
| ex 3/6, `services/battle.py` | Exhaustive search, 230 ffmpeg calls | Binary search, 41 s -> 5 s |
| ex 5, repo | CRLF in `worker.sh` on Windows | `.gitattributes` |
| ex 6, S1 numbers | 33.59 dB vs 27.71 dB | Different ffmpeg versions, documented |
| ex 7, tests | AI test with wrong name and tolerance | Parametrized, tolerance 2 and comment |
| ex 8, diagram | 3 errors | Checked against code, corrected |
| ex 9, images | 2.09 GB, 45 s rebuild | Multi-stage, caching, 809 MB, 0.5 s |
| ex 10 | A1, A2, A5, A6, A7, A8 | `AI_ATTACKS.md` |
