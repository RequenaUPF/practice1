I have a FastAPI project (Python 3.10+). ffmpeg and ffprobe must never be called with
subprocess directly: the project has `services/ffmpeg_runner.py` with

    def ffprobe(args, timeout=60):
        """Runs `ffprobe -v error -of json <args>` and returns the parsed JSON (dict).
        Raises RuntimeError if ffprobe fails."""

and `services.ffmpeg_runner.job_dir()`, a context manager that yields a fresh temporary
folder (pathlib.Path) and deletes it afterwards. Every file ffprobe reads must be inside
that folder.

Write the file `app/routes/tracks.py` with `router = APIRouter()` and one endpoint:

POST /tracks  (multipart form, field `file`: an MP4 or any media file)

It must say how many tracks the file contains and the type and codec of each track, as JSON:

    {"track_count": 4,
     "tracks": [{"index": 0, "type": "video", "codec": "h264"},
                {"index": 1, "type": "audio", "codec": "aac"}, ...]}

Return 400 if the file is empty or is not a media file ffprobe can read.
Also write `tests/test_tracks.py` (pytest + fastapi.testclient) that creates its own small
test video with ffmpeg. Give me only the two files, complete, ready to paste.
