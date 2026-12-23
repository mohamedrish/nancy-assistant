import ctypes
import difflib
import re
import subprocess
import time

VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3
VK_VOLUME_UP = 0xAF
VK_VOLUME_DOWN = 0xAE

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002

APPLE_MUSIC_AUMID = "AppleInc.AppleMusicWin_nzyj5cx40ttqa!App"

# Apple Music result rows are named like "Believer Song · Imagine Dragons" (narrow
# no-break spaces around the dot).
_SONG_ROW = re.compile(r"^(?P<title>.+?) Song\s*·\s*(?P<artist>.+)$")


def _press_key(vk_code: int) -> None:
    ctypes.windll.user32.keybd_event(vk_code, 0, KEYEVENTF_EXTENDEDKEY, 0)
    time.sleep(0.05)
    ctypes.windll.user32.keybd_event(vk_code, 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)


def launch_apple_music() -> str:
    try:
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{APPLE_MUSIC_AUMID}"])
        return "Launched Apple Music"
    except Exception as e:
        return f"Error launching Apple Music: {e}"


def media_key(action: str) -> str:
    mapping = {
        "play_pause": VK_MEDIA_PLAY_PAUSE,
        "next": VK_MEDIA_NEXT_TRACK,
        "previous": VK_MEDIA_PREV_TRACK,
        "volume_up": VK_VOLUME_UP,
        "volume_down": VK_VOLUME_DOWN,
    }
    vk = mapping.get(action)
    if vk is None:
        return f"Error: unknown media action '{action}'. Use one of: {list(mapping)}"
    _press_key(vk)
    return f"Sent media key: {action}"


# --- Apple Music UI automation ---------------------------------------------------------
# Apple Music for Windows has no public API, so these drive its window through UI
# Automation (the accessibility interface). They depend on the app's current layout and
# may need adjusting after an Apple Music update.


def _main_window(timeout: float = 12.0):
    """The main Apple Music window, opening/restoring it if needed (it's hidden while
    the Mini Player is showing)."""
    from pywinauto import Desktop

    def find():
        for w in Desktop(backend="uia").windows(title="Apple Music"):
            if w.is_visible():
                return w
        return None

    win = find()
    if win is None:
        launch_apple_music()
        deadline = time.time() + timeout
        while win is None and time.time() < deadline:
            time.sleep(0.5)
            win = find()
    if win is None:
        raise RuntimeError("Apple Music's main window didn't open")
    return win


def now_playing() -> str:
    """What Apple Music is currently playing, from the player bar."""
    try:
        win = _main_window()
    except Exception as e:
        return f"Couldn't read Apple Music: {e}"
    for group in win.descendants(control_type="Group"):
        if group.element_info.automation_id == "LCD":
            name = (group.element_info.name or "").strip()
            return f"Now playing: {name}" if name else "Nothing is playing."
    return "Couldn't find Apple Music's player bar."


def _start_item(win, item) -> None:
    """Start playing a list row: Invoke if supported, else select + Enter, else double-click."""
    try:
        item.invoke()
        return
    except Exception:
        pass
    try:
        item.select()
        win.set_focus()
        item.type_keys("{ENTER}")
        return
    except Exception:
        pass
    item.double_click_input()


def _play_from_menu(win, row) -> bool:
    """Play a song row via its right-click menu ('Play "<song>"'). Invoking or double-clicking
    a search result only opens its album, so this is the reliable way to start one song."""
    from pywinauto import Desktop

    try:
        win.set_focus()
        row.right_click_input()
    except Exception:
        return False
    deadline = time.time() + 3
    while time.time() < deadline:
        time.sleep(0.4)
        for w in Desktop(backend="uia").windows(title="Apple Music"):
            for item in w.descendants(control_type="MenuItem"):
                name = item.element_info.name or ""
                if name.startswith("Play \u201c") or name.startswith('Play "'):
                    try:
                        item.invoke()
                    except Exception:
                        item.click_input()
                    return True
    return False


_TRANSPORT = {
    "play_pause": "TransportControl_PlayPauseStop",
    "next": "TransportControl_SkipForward",
    "previous": "TransportControl_SkipBack",
    "shuffle": "ShuffleButton",
    "repeat": "RepeatButton",
}


def transport(action: str) -> str:
    """Press one of Apple Music's own player buttons (play_pause, next, previous, shuffle,
    repeat). Unlike media keys, this can't end up controlling a different app."""
    aid = _TRANSPORT.get(action)
    if aid is None:
        return f"Unknown action '{action}'."
    try:
        win = _main_window()
    except Exception as e:
        return f"Couldn't open Apple Music: {e}"
    button = next((c for c in win.descendants(control_type="Button") if c.element_info.automation_id == aid), None)
    if button is None:
        return f"Couldn't find Apple Music's {action} button."
    if not button.is_enabled():
        return "Nothing is queued in Apple Music. Ask me to play a song or playlist first."
    try:
        button.invoke()
    except Exception:
        button.click_input()
    time.sleep(1.0)
    return "ok"


def is_playing() -> bool:
    try:
        win = _main_window()
    except Exception:
        return False
    button = next((c for c in win.descendants(control_type="Button")
                   if c.element_info.automation_id == _TRANSPORT["play_pause"]), None)
    return button is not None and (button.element_info.name or "") == "Pause"


def _wait_until_playing(win, title: str, timeout: float = 6.0) -> bool:
    deadline = time.time() + timeout
    want = title.lower()
    while time.time() < deadline:
        for group in win.descendants(control_type="Group"):
            if group.element_info.automation_id == "LCD" and want in (group.element_info.name or "").lower():
                return True
        time.sleep(0.5)
    return False


def _best_song(rows, query: str):
    """Pick the result row that best matches the query, preferring the plain version of
    a song over remixes/live/acoustic versions unless the query asks for one."""
    q = query.lower()
    best, best_score = None, 0.0
    for row in rows:
        m = _SONG_ROW.match(row.element_info.name or "")
        if not m:
            continue
        title, artist = m["title"], m["artist"]
        score = difflib.SequenceMatcher(None, q, f"{title} {artist}".lower()).ratio()
        extra = re.findall(r"[\(\[]([^\)\]]+)[\)\]]", title.lower())
        if extra and not any(word in q for e in extra for word in e.split()):
            score -= 0.25
        if score > best_score:
            best, best_score = row, score
    return best


def search_and_play(query: str) -> str:
    """Search Apple Music for a song (optionally with the artist) and play the best match."""
    try:
        win = _main_window()
        win.set_focus()
        box = win.descendants(control_type="Edit")
        box = next(b for b in box if b.element_info.automation_id == "TextBox")
        box.set_focus()
        box.set_edit_text(query)
        box.type_keys("{ENTER}")

        row = None
        deadline = time.time() + 10
        while row is None and time.time() < deadline:
            time.sleep(1.0)
            row = _best_song(win.descendants(control_type="ListItem"), query)
        if row is None:
            return f"Apple Music didn't find a song matching '{query}'."

        title = _SONG_ROW.match(row.element_info.name)["title"]
        artist = _SONG_ROW.match(row.element_info.name)["artist"]
        if not _play_from_menu(win, row):
            _start_item(win, row)
        if _wait_until_playing(win, title):
            return f"Playing {title} by {artist}."
        return f"Found {title} by {artist} but couldn't confirm it started playing."
    except Exception as e:
        return f"Couldn't play '{query}' in Apple Music: {e}"


def _playlist_rows(win):
    return [
        row for row in win.descendants(control_type="ListItem")
        if "IKIND:ePlaylist" in (row.element_info.automation_id or "")
    ]


def list_playlists() -> str:
    try:
        names = [row.element_info.name for row in _playlist_rows(_main_window())]
    except Exception as e:
        return f"Couldn't read Apple Music: {e}"
    return "Playlists: " + ", ".join(names) if names else "No playlists found."


def play_playlist(name: str) -> str:
    """Open one of the user's Apple Music playlists by name and start playing it."""
    try:
        win = _main_window()
        win.set_focus()
        rows = {row.element_info.name: row for row in _playlist_rows(win)}
        by_lower = {k.lower(): k for k in rows}
        match = difflib.get_close_matches(name.lower(), by_lower, n=1, cutoff=0.6)
        if not match:
            return f"No playlist called '{name}'. You have: {', '.join(rows)}"
        playlist = by_lower[match[0]]

        rows[playlist].select()
        play = None
        deadline = time.time() + 8
        while play is None and time.time() < deadline:
            time.sleep(0.8)
            play = next(
                (b for b in win.descendants(control_type="Button")
                 if (b.element_info.name or "").strip() == "Play"),
                None,
            )
        if play is None:
            return f"Opened the playlist {playlist} but couldn't find its Play button."
        play.invoke()
        return f"Playing your {playlist} playlist."
    except Exception as e:
        return f"Couldn't play the playlist '{name}': {e}"


def launch_app(name_or_path: str) -> str:
    try:
        subprocess.Popen(["cmd", "/c", "start", "", name_or_path])
        return f"Launched {name_or_path}"
    except Exception as e:
        return f"Error launching {name_or_path}: {e}"
