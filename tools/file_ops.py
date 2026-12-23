import os
import shutil
from pathlib import Path

from core.guardrails import confirm
from core.user_folders import resolve_user_path


def _resolve(path: str) -> Path:
    """Expand both ~ and Windows-style %VARS% before treating a string as a path —
    local models sometimes write literal %USERPROFILE%\\... paths."""
    return Path(os.path.expandvars(resolve_user_path(path))).expanduser()


def read_file(path: str) -> str:
    p = _resolve(path)
    if not p.exists():
        return f"Error: {path} does not exist"
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return f"Error reading {path}: {e}"


def write_file(path: str, content: str) -> str:
    p = _resolve(path)
    if p.exists():
        if not confirm(f"Overwrite the file {p.name} in {p.parent.name}?", detail=str(p)):
            return "denied_by_user"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"Wrote {len(content)} characters to {p}"


def delete_file(path: str) -> str:
    p = _resolve(path)
    if not p.exists():
        return f"Error: {path} does not exist"
    if not confirm(f"Delete the file {p.name} in {p.parent.name}?", detail=str(p)):
        return "denied_by_user"
    p.unlink()
    return f"Deleted {p}"


def delete_dir(path: str) -> str:
    p = _resolve(path)
    if not p.exists():
        return f"Error: {path} does not exist"
    if not confirm(f"Delete the folder {p.name} and everything inside it?", detail=str(p)):
        return "denied_by_user"
    shutil.rmtree(p)
    return f"Deleted directory {p}"


def list_dir(path: str = ".") -> str:
    p = _resolve(path)
    if not p.exists():
        return f"Error: {path} does not exist"
    entries = sorted(os.listdir(p))
    return "\n".join(entries) if entries else "(empty)"
