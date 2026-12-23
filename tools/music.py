"""One place for music on both apps: Apple Music (tools/media.py) and Spotify
(tools/spotify.py). Picks the app the user named, else the one that's playing, else the
default app (which the user can change by voice; remembered in state/music.json)."""

import json
from pathlib import Path

from tools import media, spotify

APPS = ("apple music", "spotify")
_STATE = Path(__file__).parent.parent / "state" / "music.json"


def _norm(app: str) -> str:
    a = (app or "").lower().strip()
    if "spot" in a:
        return "spotify"
    if "apple" in a or "itunes" in a:
        return "apple music"
    return ""


def get_default() -> str:
    try:
        return _norm(json.loads(_STATE.read_text(encoding="utf-8"))["default"]) or "apple music"
    except Exception:
        return "apple music"


def set_default_app(app: str) -> str:
    a = _norm(app)
    if not a:
        return "The music app must be Apple Music or Spotify."
    _STATE.parent.mkdir(exist_ok=True)
    _STATE.write_text(json.dumps({"default": a}), encoding="utf-8")
    return f"{a.title()} is now the default for music."


def _apple_music_window():
    """Apple Music's window if it's open (without opening it)."""
    from pywinauto import Desktop

    for w in Desktop(backend="uia").windows(title="Apple Music"):
        return w
    return None


def _apple_music_playing() -> str:
    """The song Apple Music is playing ('' if it's closed or paused: the display keeps
    showing the song while paused, so the play/pause button decides)."""
    w = _apple_music_window()
    if w is None:
        return ""
    try:
        button = next((c for c in w.descendants(control_type="Button")
                       if c.element_info.automation_id == "TransportControl_PlayPauseStop"), None)
        if button is None or (button.element_info.name or "") != "Pause":
            return ""
        for g in w.descendants(control_type="Group"):
            if g.element_info.automation_id == "LCD":
                return (g.element_info.name or "").strip()
    except Exception:
        pass
    return ""


def _spotify_playing() -> str:
    w = spotify._spotify_window()
    if w is None:
        return ""
    title = spotify._clean(w.window_text())
    return "" if title.lower() in spotify._IDLE_TITLES else title


def _which(app: str) -> str:
    """The app to use: the one named, else the one playing, else the default."""
    a = _norm(app)
    if a:
        return a
    if _spotify_playing():
        return "spotify"
    if _apple_music_playing():
        return "apple music"
    return get_default()


def play(query: str, app: str = "", kind: str = "song") -> str:
    """Play a song, artist or album. app: 'Apple Music', 'Spotify' or empty for the default."""
    a = _norm(app) or get_default()
    if a == "spotify":
        return spotify.play(query, kind)
    return media.search_and_play(query)


def play_playlist(name: str, app: str = "") -> str:
    a = _norm(app) or get_default()
    return spotify.play_playlist(name) if a == "spotify" else media.play_playlist(name)


def list_playlists(app: str = "") -> str:
    a = _norm(app) or get_default()
    return spotify.list_playlists() if a == "spotify" else media.list_playlists()


def control(action: str, app: str = "") -> str:
    """play, pause, next, previous, shuffle or repeat, on the app that's playing."""
    a = _which(app)
    action = action.lower().strip()
    if a == "spotify":
        return spotify.control(action)
    keys = {"play": "play_pause", "resume": "play_pause", "pause": "play_pause", "stop": "play_pause",
            "next": "next", "skip": "next", "previous": "previous", "back": "previous",
            "shuffle": "shuffle", "repeat": "repeat"}
    if action not in keys:
        return "Action must be play, pause, next, previous, shuffle or repeat."
    playing = media.is_playing() if _apple_music_window() is not None else False
    if action in ("pause", "stop") and not playing:
        return "Nothing is playing."
    if action in ("play", "resume") and playing:
        return "Apple Music is already playing."
    result = media.transport(keys[action])
    if result != "ok":
        return result
    if action in ("next", "skip", "previous", "back"):
        import time
        time.sleep(1.0)
        return now_playing()
    return {"play_pause": "Paused Apple Music." if playing else "Playing on Apple Music.",
            "shuffle": "Toggled shuffle.", "repeat": "Changed repeat."}[keys[action]]


def now_playing() -> str:
    s, m = _spotify_playing(), _apple_music_playing()
    if s:
        return f"Spotify is playing {s}."
    if m:
        return f"Apple Music is playing {m}."
    return "Nothing is playing right now."


def volume(level: str) -> str:
    """'up', 'down', or a number 0-100 (a number sets Spotify's own volume)."""
    level = str(level).strip().lower()
    if level in ("up", "louder"):
        for _ in range(3):
            media.media_key("volume_up")
        return "Turned the volume up."
    if level in ("down", "lower", "quieter"):
        for _ in range(3):
            media.media_key("volume_down")
        return "Turned the volume down."
    if level.rstrip("%").isdigit():
        return spotify.set_volume(int(level.rstrip("%")))
    return "Say up, down, or a number from 0 to 100."
