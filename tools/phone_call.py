"""Place phone calls through Phone Link, which dials on the paired iPhone over Bluetooth,
so the call comes from the user's real number."""

from core.guardrails import confirm
from tools.app_launch import PHONE_LINK, launch_uri_in_app
from tools.contacts import resolve


def make_call(to: str) -> str:
    found = resolve(to)
    if not found:
        return (f"I don't have a number for '{to}'. Ask the user for it (with the country code) "
                f"and save it with add_contact first.")
    name, number = found

    if not confirm(f"Call {name}?", detail=number):
        return "denied_by_user"

    from tools.phone_text import _is_connected, _phone_link_window
    try:
        if not _is_connected(_phone_link_window()):
            return "Phone Link isn't connected to the iPhone right now, so I couldn't place the call."
    except Exception:
        pass  # couldn't read the window; let the call attempt report its own result

    if not launch_uri_in_app(f"tel:{number}", PHONE_LINK):
        return "Couldn't open Phone Link to place the call. Is it installed and paired with the iPhone?"
    return f"Calling {name} through Phone Link on your iPhone."
