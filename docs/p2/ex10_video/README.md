# How the ex 10 video was made (by the agent)

`monster_api_p2.mp4`: 3:00, 1280x720, 30 fps, H.264, silent track (room for Marc's voice-over
or music). **Not in git** (videos never are): it is in `Lab4/video_final/` on Marc's computer.
Format: a trailer/tutorial with 4 chapters (GUI, Codec Wars, ladder + HLS, the AI pipeline)
and the "bug that almost won the war".

| File | What |
|---|---|
| `rec.py` | Playwright + Chrome records the GUI against the running API (AV1 job, ladder -> HLS job, forced quality switches) |
| `grid.py` | encodes BBB 8-18 s at a 500 kbps target with the 4 codecs (`services/transcode.py`) for the 2x2 comparison |
| `cards.py` | title and chapter cards, charts and caption bars (Pillow, Inter font) |
| `render.sh` | one encoded file per scene, joined with the concat demuxer, silent AAC track |
| `contact_sheet.jpg` | 12 frames of the final video |

Every number on screen comes from `evidence/p2/` (Codec Wars table, ladder JSON, ex 8 metrics).
The scripts use the sandbox paths where they were run (`/home/claude/...`): adjust them to
re-render.
