"""Nancy's two modes.

voice:  she talks to you, as normal.
silent: she never speaks; answers and questions are shown as text on the HUD.

The current mode is remembered across restarts in state/mode.json."""

import json
from pathlib import Path

from config import NANCY_MODE

VOICE, SILENT = "voice", "silent"

_STATE_FILE = Path(__file__).parent.parent / "state" / "mode.json"
_mode = None


def get_mode() -> str:
    global _mode
    if _mode is None:
        try:
            _mode = json.loads(_STATE_FILE.read_text(encoding="utf-8"))["mode"]
        except Exception:
            _mode = NANCY_MODE
        if _mode not in (VOICE, SILENT):
            _mode = VOICE
    return _mode


def set_mode(mode: str) -> None:
    global _mode
    _mode = mode
    try:
        _STATE_FILE.parent.mkdir(exist_ok=True)
        _STATE_FILE.write_text(json.dumps({"mode": mode}), encoding="utf-8")
    except OSError as e:
        print(f"Couldn't save the mode: {e}")


def is_silent() -> bool:
    return get_mode() == SILENT
