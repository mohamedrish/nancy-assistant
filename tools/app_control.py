"""Open, switch between, close and control any app on the laptop.

Apps are found through the Start menu's own list (Get-StartApps), so anything Windows
can launch from Start can be opened by name, whether it's a Store app (Outlook,
WhatsApp, Calculator) or a regular program (Chrome, Word, Discord).

Inside an app, windows are read and driven through UI Automation (the accessibility
interface): reading what's on screen, clicking buttons by their name, typing into
fields and pressing shortcut keys."""

import difflib
import json
import os
import re
import subprocess
import time
from functools import lru_cache
from urllib.parse import quote

from core.guardrails import confirm

# Clicking a control with one of these names can't be undone, so it is confirmed first.
_RISKY_CONTROL = re.compile(
    r"\b(send|delete|remove|discard|buy|purchase|pay|checkout|order|submit|post|publish|"
    r"uninstall|format|erase|sign ?out|log ?out|unsubscribe|transfer|empty trash|reply all)\b",
    re.IGNORECASE,
)

# Spoken names that differ from what the Start menu calls the app.
_ALIASES = {
    "chrome": "Google Chrome", "edge": "Microsoft Edge", "vs code": "Visual Studio Code",
    "vscode": "Visual Studio Code", "code": "Visual Studio Code", "teams": "Microsoft Teams",
    "file explorer": "File Explorer", "explorer": "File Explorer", "files": "File Explorer",
    "mail": "Outlook", "email": "Outlook", "calculator": "Calculator", "settings": "Settings",
    "camera": "Camera", "word": "Word", "excel": "Excel", "powerpoint": "PowerPoint",
    "task manager": "Task Manager",
}


# --- finding and launching apps --------------------------------------------------------

@lru_cache(maxsize=1)
def _start_apps() -> dict[str, str]:
    """Name -> AppID for every app in the Start menu."""
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress"],
        capture_output=True, text=True, encoding="utf-8", timeout=30,
    ).stdout
    apps = json.loads(out or "[]")
    if isinstance(apps, dict):
        apps = [apps]
    return {a["Name"]: a["AppID"] for a in apps if a.get("Name") and a.get("AppID")}


def _find_app(name: str):
    """Best Start-menu match for a spoken app name, or None."""
    apps = _start_apps()
    wanted = _ALIASES.get(name.strip().lower(), name.strip())
    by_lower = {n.lower(): n for n in apps}
    if wanted.lower() in by_lower:
        return by_lower[wanted.lower()]
    # whole-word containment first ("outlook" -> "Outlook (new)"), then fuzzy spelling
    contains = [n for n in apps if re.search(rf"\b{re.escape(wanted.lower())}\b", n.lower())]
    if contains:
        return min(contains, key=len)
    close = difflib.get_close_matches(wanted.lower(), list(by_lower), n=1, cutoff=0.75)
    return by_lower[close[0]] if close else None


def list_apps(query: str = "") -> str:
    """Installed apps, optionally only those whose name contains query."""
    names = sorted(_start_apps(), key=str.lower)
    if query:
        names = [n for n in names if query.lower() in n.lower()]
    if not names:
        return f"No installed app matches '{query}'."
    return f"{len(names)} apps: " + ", ".join(names[:80]) + (" ..." if len(names) > 80 else "")


def open_app(name: str) -> str:
    """Open an installed app by name (e.g. 'Outlook', 'Chrome', 'Calculator')."""
    app = _find_app(name)
    if app is None:
        hint = difflib.get_close_matches(name.lower(), [n.lower() for n in _start_apps()], n=3, cutoff=0.4)
        return (f"No installed app called '{name}'."
                + (f" Did you mean: {', '.join(hint)}?" if hint else ""))
    if _focus(app, quiet=True):
        return f"{app} was already open; I brought it to the front."
    subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{_start_apps()[app]}"])
    return f"Opened {app}."


def open_website(url: str) -> str:
    """Open a web address in the default browser."""
    if not re.match(r"^[a-z][a-z0-9+.-]*://", url, re.I):
        url = "https://" + url
    os.startfile(url)
    return f"Opened {url} in your browser."


def open_path(path: str) -> str:
    """Open a file or folder with its default app."""
    from core.user_folders import resolve_user_path
    real = os.path.expandvars(os.path.expanduser(resolve_user_path(path)))
    if not os.path.exists(real):
        return f"'{path}' doesn't exist."
    os.startfile(real)
    return f"Opened {real}."


# --- windows ----------------------------------------------------------------------------

def _windows():
    from pywinauto import Desktop

    wins = []
    for w in Desktop(backend="uia").windows():
        try:
            title = w.window_text()
            if title in ("Taskbar", "Program Manager", "Nancy"):
                continue
            if title and (w.is_visible() or w.get_show_state() == 2):  # 2 = minimized
                wins.append(w)
        except Exception:
            pass
    return wins


def _match_window(name: str):
    """The open window whose title best matches name."""
    wins = _windows()
    if not wins:
        return None
    target = _ALIASES.get(name.strip().lower(), name.strip()).lower()
    for w in wins:  # exact word match in the title first
        if re.search(rf"\b{re.escape(target)}\b", w.window_text().lower()):
            return w
    # by program name: some apps put other things in their title (Spotify shows the song)
    import psutil
    for w in wins:
        try:
            exe = psutil.Process(w.element_info.process_id).name().lower().removesuffix(".exe")
        except Exception:
            continue
        if exe == target.replace(" ", "") or exe == target.split(" ")[0]:
            return w
    titles = [w.window_text().lower() for w in wins]
    close = difflib.get_close_matches(target, titles, n=1, cutoff=0.5)
    return wins[titles.index(close[0])] if close else None


def list_open_windows() -> str:
    titles = [w.window_text() for w in _windows()]
    return "Open windows: " + "; ".join(titles) if titles else "No windows are open."


def _focus(name: str, quiet: bool = False):
    w = _match_window(name)
    if w is None:
        return None if quiet else f"No open window matches '{name}'."
    try:
        if w.get_show_state() == 2:  # minimized
            w.restore()
        w.set_focus()
    except Exception:
        pass
    return w


def switch_to(name: str) -> str:
    """Bring an open app's window to the front."""
    w = _focus(name)
    return w if isinstance(w, str) else f"Switched to {w.window_text()}."


def window_action(name: str, action: str) -> str:
    """minimize, maximize, restore or close an app's window. Closing is the same as
    clicking X, so the app still asks to save unsaved work."""
    w = _match_window(name)
    if w is None:
        return f"No open window matches '{name}'."
    title = w.window_text()
    action = action.lower().strip()
    try:
        if action == "minimize":
            w.minimize()
        elif action == "maximize":
            w.maximize()
        elif action == "restore":
            w.restore()
        elif action == "close":
            w.close()
        else:
            return "Action must be minimize, maximize, restore or close."
    except Exception as e:
        return f"Couldn't {action} {title}: {e}"
    return f"{action.capitalize()}d {title}." if action != "close" else f"Closed {title}."


# --- inside a window --------------------------------------------------------------------

_READ_TYPES = ("Button", "Edit", "ListItem", "MenuItem", "TabItem", "Hyperlink", "CheckBox",
               "TreeItem", "Text", "DataItem", "Document", "ComboBox", "RadioButton")


def _controls(win, limit=400):
    found = []
    for c in win.descendants():
        try:
            info = c.element_info
            name = (info.name or "").strip()
            if info.control_type in _READ_TYPES and name and c.is_visible():
                found.append((info.control_type, name, c))
        except Exception:
            pass
        if len(found) >= limit:
            break
    return found


def read_window(name: str, max_items: int = 60) -> str:
    """What's visible in an app's window: its buttons, fields, list items and text,
    so you can decide what to click or type next."""
    w = _match_window(name)
    if w is None:
        return f"No open window matches '{name}'."
    seen, lines = set(), []
    for kind, label, _ in _controls(w):
        label = re.sub(r"\s+", " ", label)[:120]
        if (kind, label) in seen:
            continue
        seen.add((kind, label))
        lines.append(f"[{kind}] {label}")
        if len(lines) >= max_items:
            lines.append("... (more not shown)")
            break
    if not lines:
        return f"{w.window_text()} is open but shows nothing readable."
    return f"Window '{w.window_text()}':\n" + "\n".join(lines)


def _find_control(win, label: str, kinds=None):
    candidates = [(k, n, c) for k, n, c in _controls(win) if not kinds or k in kinds]
    if not candidates:
        return None
    lower = label.lower().strip()
    for k, n, c in candidates:  # exact, then starts-with, then contains, then fuzzy
        if n.lower() == lower:
            return k, n, c
    for k, n, c in candidates:
        if n.lower().startswith(lower):
            return k, n, c
    for k, n, c in candidates:
        if lower in n.lower():
            return k, n, c
    names = [n.lower() for _, n, _ in candidates]
    close = difflib.get_close_matches(lower, names, n=1, cutoff=0.6)
    return candidates[names.index(close[0])] if close else None


def click(window: str, control: str) -> str:
    """Click a button, link, tab, menu item or list item by its visible name."""
    w = _focus(window)
    if isinstance(w, str):
        return w
    found = _find_control(w, control)
    if found is None:
        return f"No '{control}' in {w.window_text()}. Use read_window to see what's there."
    kind, label, c = found
    if _RISKY_CONTROL.search(label) and not confirm(f"Click {label} in {w.window_text()}?", detail=label):
        return "denied_by_user"
    try:
        if kind in ("ListItem", "TreeItem", "DataItem", "TabItem"):
            try:
                c.select()
            except Exception:
                c.invoke()
        else:
            c.invoke()
    except Exception:
        try:
            c.click_input()
        except Exception as e:
            return f"Couldn't click '{label}': {e}"
    return f"Clicked '{label}' ({kind}) in {w.window_text()}."


def open_item(window: str, item: str) -> str:
    """Open a list item (an email, a file, a chat) by double-clicking it."""
    w = _focus(window)
    if isinstance(w, str):
        return w
    found = _find_control(w, item, kinds=("ListItem", "TreeItem", "DataItem", "Hyperlink"))
    if found is None:
        return f"No item matching '{item}' in {w.window_text()}."
    kind, label, c = found
    try:
        c.double_click_input()
    except Exception as e:
        return f"Couldn't open '{label}': {e}"
    return f"Opened '{label[:80]}'."


def type_text(window: str, text: str, field: str = "") -> str:
    """Type text into an app: into the named field, or wherever the cursor is. Does not
    press Enter (use press_keys for that), so nothing is sent by typing alone."""
    w = _focus(window)
    if isinstance(w, str):
        return w
    if field:
        found = _find_control(w, field, kinds=("Edit", "Document", "ComboBox"))
        if found is None:
            return f"No field '{field}' in {w.window_text()}."
        _, label, c = found
        try:
            c.set_focus()
            c.set_edit_text(text)
            return f"Typed into '{label}' in {w.window_text()}."
        except Exception:
            c.click_input()
    from pywinauto.keyboard import send_keys
    send_keys(_escape_keys(text), with_spaces=True, with_newlines=False, pause=0.01)
    return f"Typed the text in {w.window_text()}."


def _escape_keys(text: str) -> str:
    """send_keys treats + ^ % ~ ( ) { } [ ] as special; escape them to type them literally."""
    return re.sub(r"([+^%~(){}\[\]])", r"{\1}", text)


_KEY_NAMES = {
    "enter": "{ENTER}", "tab": "{TAB}", "esc": "{ESC}", "escape": "{ESC}", "backspace": "{BACKSPACE}",
    "delete": "{DELETE}", "up": "{UP}", "down": "{DOWN}", "left": "{LEFT}", "right": "{RIGHT}",
    "home": "{HOME}", "end": "{END}", "pageup": "{PGUP}", "pagedown": "{PGDN}", "space": " ",
    **{f"f{i}": f"{{F{i}}}" for i in range(1, 13)},
}
_MODIFIERS = {"ctrl": "^", "control": "^", "shift": "+", "alt": "%"}


def press_keys(keys: str, window: str = "") -> str:
    """Press a shortcut like 'ctrl+s', 'alt+f4', 'enter', 'ctrl+shift+t' (several can be
    separated by spaces, e.g. 'down down enter')."""
    if window:
        w = _focus(window)
        if isinstance(w, str):
            return w
    from pywinauto.keyboard import send_keys
    sequence = ""
    for combo in keys.lower().split():
        parts = combo.split("+")
        mods = "".join(_MODIFIERS.get(p, "") for p in parts[:-1])
        key = parts[-1]
        if key == "win" or "win" in parts[:-1]:
            return "Windows-key shortcuts aren't supported."
        sequence += mods + _KEY_NAMES.get(key, key if len(key) == 1 else "")
    if not sequence:
        return f"Didn't understand the keys '{keys}'."
    send_keys(sequence, pause=0.05)
    return f"Pressed {keys}."
