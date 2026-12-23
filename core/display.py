"""Things a tool wants shown on the HUD exactly as it made them (an email list, an open
email), instead of trusting the language model to copy them into its reply.

Tools call show(); after each request nancy.py takes() it and puts it on the HUD."""

import threading

_lock = threading.Lock()
_pending: list[str] = []


def show(text: str) -> None:
    with _lock:
        _pending.append(text)


_status_handler = None


def set_status_handler(fn) -> None:
    """fn(text, speak) is called by status(); nancy.py shows it on the HUD (and says it
    out loud in voice mode when speak is True)."""
    global _status_handler
    _status_handler = fn


def status(text: str, speak: bool = False) -> None:
    """Tell the user what's happening during a slow step ("Hold it up to the camera")."""
    if _status_handler is not None:
        try:
            _status_handler(text, speak)
        except Exception:
            pass


_images: list[str] = []


def show_image(path: str) -> None:
    """A photo or drawing to show on the HUD."""
    with _lock:
        _images.append(path)


def take_image() -> str:
    """The newest image shown since the last call ('' if none)."""
    with _lock:
        path = _images[-1] if _images else ""
        _images.clear()
    return path


def take() -> str:
    """Everything shown since the last take(); only the newest panel is kept, since each one
    replaces the one before it (e.g. opening an email replaces the email list)."""
    with _lock:
        text = _pending[-1] if _pending else ""
        _pending.clear()
    return text
