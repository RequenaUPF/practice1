"""Make `app` and `services` importable when running pytest from the repo root."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def pytest_configure(config):
    """In docker compose (FFMPEG_MODE=volume) ffmpeg runs in ANOTHER container that only
    shares /data with this one: test files made in /tmp would be invisible to it. So the
    pytest temporary folders (tmp_path, tmp_path_factory) go inside DATA_DIR.
    Found by running the tests with the worker in its own /tmp (S2, before adding CI)."""
    import os
    if os.environ.get("FFMPEG_MODE") == "volume" and not config.option.basetemp:
        from services.ffmpeg_runner import DATA_DIR
        config.option.basetemp = str(Path(DATA_DIR) / "pytest")
