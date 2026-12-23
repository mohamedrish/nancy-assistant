"""Make Nancy launch automatically every time you log in to Windows.

    python setup_autostart.py           # turn autostart on
    python setup_autostart.py --remove  # turn it off again

It puts a "Nancy" shortcut in your Windows Startup folder that runs nancy.py with
pythonw (no console window). Since there's no console, Nancy's output goes to
logs/nancy.log — check there if she doesn't seem to be working after login.
"""

import os
import subprocess
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).parent.resolve()
STARTUP_DIR = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
SHORTCUT_PATH = STARTUP_DIR / "Nancy.lnk"
OLD_BAT_PATH = STARTUP_DIR / "Start Nancy.bat"  # created by an earlier version of this script

PYTHONW = Path(sys.executable).parent / "pythonw.exe"


def _ps_quote(value) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def install():
    if not STARTUP_DIR.exists():
        print(f"Startup folder not found at {STARTUP_DIR}")
        return 1
    if not PYTHONW.exists():
        print(f"pythonw.exe not found next to {sys.executable}")
        return 1

    script = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut(" + _ps_quote(SHORTCUT_PATH) + ");"
        "$s.TargetPath = " + _ps_quote(PYTHONW) + ";"
        "$s.Arguments = " + _ps_quote(f'"{PROJECT_DIR / "nancy.py"}"') + ";"
        "$s.WorkingDirectory = " + _ps_quote(PROJECT_DIR) + ";"
        "$s.Description = 'Nancy voice assistant';"
        "$s.Save()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True)

    if OLD_BAT_PATH.exists():
        OLD_BAT_PATH.unlink()

    print(f"Created {SHORTCUT_PATH}")
    print("Nancy will start automatically the next time you log in.")
    print("To turn this off: python setup_autostart.py --remove")
    return 0


def remove():
    removed = False
    for path in (SHORTCUT_PATH, OLD_BAT_PATH):
        if path.exists():
            path.unlink()
            print(f"Removed {path}")
            removed = True
    if not removed:
        print("Autostart wasn't set up — nothing to remove.")
    return 0


if __name__ == "__main__":
    sys.exit(remove() if "--remove" in sys.argv else install())
