"""Where the user's Desktop, Documents, etc. really are.

On this laptop Windows keeps them inside OneDrive (C:\\Users\\<you>\\OneDrive\\Desktop), so the
plain ~/Desktop folder exists but is empty. These are read from Windows' own settings."""

import os
import re
import winreg
from functools import lru_cache
from pathlib import Path

# Registry value name for each folder under "User Shell Folders".
_KEYS = {
    "Desktop": "Desktop",
    "Documents": "Personal",
    "Downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
    "Pictures": "My Pictures",
    "Music": "My Music",
    "Videos": "My Video",
}


@lru_cache(maxsize=1)
def user_folders() -> dict[str, Path]:
    folders = {}
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
        )
    except OSError:
        key = None
    for name, value_name in _KEYS.items():
        path = None
        if key is not None:
            try:
                raw, _ = winreg.QueryValueEx(key, value_name)
                path = Path(os.path.expandvars(raw))
            except OSError:
                pass
        folders[name] = path if path and path.exists() else Path.home() / name
    return folders


def resolve_user_path(text: str) -> str:
    """Rewrite ~/Desktop/..., ~\\Documents\\..., C:\\Users\\<you>\\Desktop\\... and the like
    so they point at the real folders. Other paths are returned unchanged."""
    home = re.escape(str(Path.home()))
    for name, real in user_folders().items():
        pattern = rf"(?i)(~|%USERPROFILE%|\$HOME|\$env:USERPROFILE|{home})[\\/]{name}(?=[\\/]|\b|$)"
        text = re.sub(pattern, lambda _m, r=str(real): r, text)
    return text
