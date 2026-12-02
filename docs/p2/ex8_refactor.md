# P2 ex 8 - Refactor with AI

Agent: Claude Code. Before = commit in [`evidence/p2/ex8/before_commit.txt`](../../evidence/p2/ex8/before_commit.txt)
(all of P2 ex 1-7 + the ex 3 metric fix); after = the `Ex8 (P2)` commit. Same tests before and
after (146), all green on both. Raw output: [`before_metrics.txt`](../../evidence/p2/ex8/before_metrics.txt),
[`after_metrics.txt`](../../evidence/p2/ex8/after_metrics.txt),
[`git_diff_stat.txt`](../../evidence/p2/ex8/git_diff_stat.txt).

## Metrics (`app services scripts`, tests excluded)

| Metric | Before | After | Change |
|---|---|---|---|
| Python code lines (`cloc`) | 1732 | 1730 | -2 |
| Average cyclomatic complexity (`radon cc -a`) | 2.83 | 2.63 | **-7 %** |
| Functions ranked C or worse (`radon cc`) | 4 (`chart` 19, `get_video` 15, `summarize_gop` 12, `quality` 11) | 1 (`summarize_gop` 11) | -3 |
| Worst function | `chart` C (19) | `summarize_gop` C (11) | -8 |
| Average maintainability index (`radon mi`) | 71.3 | 71.2 | = |
| Test coverage (`pytest --cov`) | 95 % (1217 stmts, 61 missed) | 95 % (1233 stmts, 60 missed) | = |
| Tests | 146 passed | 146 passed | = |

`git diff --stat`: 6 files changed, 299 insertions(+), 262 deletions(-).

Per file (code lines): `app/routes/transcode.py` 197 -> 176, `app/routes/video.py` 178 -> 187,
`app/videos.py` 54 -> 59, `services/video.py` 240 -> 239, `services/transcode.py` 237 -> 239,
`scripts/codec_wars.py` 105 -> 109.

## What changed
1. **One `VideoIn` FastAPI dependency** for the input (`file`/`source`/`start`/`duration`) of
   every video endpoint, S2 and P2 (it was repeated in 15 signatures). P2's sync endpoints and
   their background-job twins share `ConvertParams` / `LadderParams`; `/gop` and `/gop/chart`
   share `GopParams`.
2. **`h264(crf, pix_fmt)`** helper: the x264 arguments were copy-pasted in 6 ffmpeg commands.
3. **`Codec.audio_args(bitrate)` + `Codec.mux_args()`**: removed the list surgery
   (`a[a.index("-b:a") + 1] = ...`) and the duplicated `+faststart` logic in the ladder.
4. Long functions split: `get_video` (-> `_server_video`, `_save_upload`, `_check_limits`),
   `quality` (-> `_metrics_graph`, `_parse_psnr_ssim`, `_read_vmaf`), the Codec Wars `chart`
   (one function per subplot), `summarize_gop` (`_size_stats`, simpler GOP lengths).
5. Enums of codecs built from `transcode.CODECS` / `HLS_CODECS`: a new codec appears in the
   API without touching the routes.

## Honest reading of the numbers
- **The code did not get shorter** (-2 lines). The first pass even made it longer
  (1728 -> 1735): splitting long functions adds `def` lines and docstrings. The real wins are
  complexity (3 of the 4 complex functions gone) and duplication (one place to change the
  input parameters, the H.264 settings, the audio per container).
- Lines are a poor target for an AI refactor: an agent asked to "reduce lines" can always
  win by packing code; we kept PEP8 (100 columns) and the comments.
- **The refactor introduced one bug**, caught by the tests: a default `Form("h264")` passed a
  plain string where the code expected an Enum (`'str' object has no attribute 'value'`):
  3 tests failed, fixed with `Form(LadderCodec("h264"))`. Another one was caught by reading the
  diff before running: `_gop` read the uploaded file twice (the second read would be empty).
