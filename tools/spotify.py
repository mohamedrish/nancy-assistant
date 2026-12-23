"""Control the Spotify desktop app: search and play songs, artists, albums and playlists,
play your own playlists, play/pause/next/previous, shuffle, repeat, volume, and what's
playing.

Spotify is a Chromium app: its page is read through UI Automation. Its window title shows
"Artist - Song" while something is playing, which is how now_playing() reads the song."""

import difflib
import os
import re
import time
from urllib.parse import quote

from tools import app_control as app

_IDLE_TITLES = {"spotify", "spotify free", "spotify premium"}


def _clean(t: str) -> str:
    return re.sub(r"\s+", " ", (t or "").replace("\xa0", " ")).strip()


def _spotify_window():
    """Spotify's main window, found by its program (its title changes to "Artist - Song"
    while playing, so it can't be found by title)."""
    import psutil
    from pywinauto import Desktop

    for w in Desktop(backend="uia").windows():
        try:
            if psutil.Process(w.element_info.process_id).name().lower() == "spotify.exe" and w.window_text():
                return w
        except Exception:
            pass
    return None


def _window(wait_tree: bool = True):
    w = _spotify_window()
    if w is None:
        if app._find_app("Spotify") is None:
            return None
        app.open_app("Spotify")
        for _ in range(20):
            time.sleep(1)
            w = _spotify_window()
            if w is not None:
                break
    if w is None:
        return None
    try:
        if w.get_show_state() == 2:
            w.restore()
    except Exception:
        pass
    if wait_tree:  # the page's accessibility tree appears a moment after it's first asked for
        for _ in range(12):
            if _button(w, "Next") is not None:
                break
            time.sleep(1)
    return w


def _button(w, *names):
    wanted = {n.lower() for n in names}
    for b in w.descendants(control_type="Button"):
        if _clean(b.element_info.name).lower() in wanted:
            return b
    return None


def _press(b):
    try:
        b.invoke()
    except Exception:
        b.click_input()


def now_playing() -> str:
    w = _window(wait_tree=False)
    if w is None:
        return "Spotify isn't open."
    title = _clean(w.window_text())
    if title.lower() in _IDLE_TITLES:
        return "Nothing is playing on Spotify."
    return f"Playing on Spotify: {title}."


def control(action: str) -> str:
    """play, pause, next, previous, shuffle (on/off toggle), repeat (toggle)."""
    w = _window()
    if w is None:
        return "Spotify isn't installed."
    action = action.lower().strip()
    names = {
        "play": ("Play",), "resume": ("Play",), "pause": ("Pause",), "stop": ("Pause",),
        "next": ("Next",), "skip": ("Next",), "previous": ("Previous",), "back": ("Previous",),
        "shuffle": ("Enable shuffle", "Enable smart shuffle", "Disable shuffle"),
        "repeat": ("Enable repeat", "Enable repeat one", "Disable repeat"),
    }.get(action)
    if names is None:
        return "Action must be play, pause, next, previous, shuffle or repeat."
    # The window title is the reliable sign of playback ("Artist - Song" while playing);
    # the Play/Pause button's name can lag behind in the accessibility tree.
    playing = _clean(w.window_text()).lower() not in _IDLE_TITLES
    if action in ("play", "resume") and playing:
        return "Spotify is already playing."
    if action in ("pause", "stop"):
        if not playing:
            return "Spotify is already paused."
        b = _button(w, "Pause") or _button(w, "Play")
        if b is None:
            return "Couldn't find Spotify's pause button."
        _press(b)
        time.sleep(1.0)
        return "Paused Spotify." if _clean(w.window_text()).lower() in _IDLE_TITLES else \
            "Pressed pause, but Spotify still seems to be playing."
    if action in ("repeat",):  # repeat is a checkbox in the player bar
        for c in w.descendants(control_type="CheckBox"):
            if "repeat" in _clean(c.element_info.name).lower():
                _press(c)
                time.sleep(0.5)
                return "Toggled repeat on Spotify."
    b = _button(w, *names)
    if b is None:
        return f"Couldn't find Spotify's {action} button."
    _press(b)
    time.sleep(1.2)
    if action in ("next", "previous", "play", "resume"):
        return now_playing()
    return {"pause": "Paused Spotify.", "stop": "Paused Spotify.",
            "shuffle": f"Shuffle {'on' if 'enable' in _clean(b.element_info.name).lower() else 'off'}."}[action]


def set_volume(percent: int) -> str:
    """Spotify's own volume, 0-100."""
    w = _window()
    if w is None:
        return "Spotify isn't installed."
    percent = max(0, min(100, int(percent)))
    for s in w.descendants(control_type="Slider"):
        if _clean(s.element_info.name).lower() == "change volume":
            rv = s.iface_range_value
            rv.SetValue(rv.CurrentMinimum + (rv.CurrentMaximum - rv.CurrentMinimum) * percent / 100)
            return f"Spotify volume set to {percent}%."
    return "Couldn't find Spotify's volume slider."


def _result_rows(w):
    for g in w.descendants(control_type="DataGrid"):
        if _clean(g.element_info.name) == "Search results":
            return g.children()
    return []


def _row_info(row):
    """(title, kind and artist line, play button) of a search result row."""
    title = _clean(row.children()[0].element_info.name) if row.children() else ""
    subtitle, play = "", None
    for c in row.descendants():
        kind, name = c.element_info.control_type, _clean(c.element_info.name)
        if kind == "DataItem" and "•" in name and not subtitle:
            subtitle = name
        elif kind == "Button" and (name == "Play" or name.lower().startswith("play ")) and play is None:
            play = c
    return title, subtitle, play


def play(query: str, kind: str = "song") -> str:
    """Search Spotify and play the best match. kind: song, artist, album or playlist."""
    w = _window()
    if w is None:
        return "Spotify isn't installed on this laptop."
    kind = (kind or "song").lower().rstrip("s")
    os.startfile(f"spotify:search:{quote(query)}")
    rows = []
    for _ in range(12):
        time.sleep(0.8)
        rows = _result_rows(w)
        if rows and _row_info(rows[0])[0]:
            break
    if not rows:
        return f"Spotify found nothing for '{query}'."
    infos = [_row_info(r) for r in rows[:25]]
    pick = next((i for i in infos if i[1].lower().startswith(kind) and i[2] is not None), None)
    if pick is None:
        pick = next((i for i in infos if i[2] is not None), None)
    if pick is None:
        return f"Found '{query}' on Spotify but couldn't find a Play button."
    title, subtitle, button = pick
    _press(button)
    time.sleep(2)
    by = subtitle.split("•", 1)[1].strip() if "•" in subtitle else ""
    return f"Playing {title}" + (f" by {by}" if by and kind != "artist" else "") + " on Spotify."


def _library_items(w):
    """{name: its Play button} for everything in Your Library."""
    items = {}
    for b in w.descendants(control_type="Button"):
        name = _clean(b.element_info.name)
        if name.startswith("Play ") and len(name) > 5:
            items.setdefault(name[5:], b)
    return items


def list_playlists() -> str:
    w = _window()
    if w is None:
        return "Spotify isn't installed."
    names = list(_library_items(w))
    return ("Your Spotify library: " + ", ".join(names[:40])) if names else "Your Spotify library is empty."


def play_playlist(name: str) -> str:
    """Play one of your own playlists (or Liked Songs, or a saved album) by name."""
    w = _window()
    if w is None:
        return "Spotify isn't installed."
    items = _library_items(w)
    if not items:
        return "Couldn't read your Spotify library."
    lower = {k.lower(): k for k in items}
    key = lower.get(name.lower()) or next((v for k, v in lower.items() if name.lower() in k), None)
    if key is None:
        close = difflib.get_close_matches(name.lower(), list(lower), n=1, cutoff=0.5)
        key = lower[close[0]] if close else None
    if key is None:
        return f"No '{name}' in your Spotify library. You have: {', '.join(list(items)[:15])}."
    _press(items[key])
    time.sleep(2)
    return f"Playing {key} on Spotify."
