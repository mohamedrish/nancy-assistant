"""Send WhatsApp messages through WhatsApp Desktop.

Opens a whatsapp://send link (which loads the chat with the text already typed), then
presses the real Send button through UI Automation. It only presses Send after checking
the message box holds exactly our text, so a stray draft in some other chat can't be
sent by mistake if the link fails to switch chats."""

import os
import time
from urllib.parse import quote

from core.guardrails import confirm
from tools.contacts import resolve

_LOAD_TIMEOUT = 20.0


def _whatsapp_window():
    from pywinauto import Desktop

    for w in Desktop(backend="uia").windows():
        if "WhatsApp" in w.window_text() and w.is_visible():
            return w
    return None


def _value(edit) -> str:
    try:
        return edit.iface_value.CurrentValue or ""
    except Exception:
        return edit.window_text() or ""


def _compose_box(win):
    """The open chat's message box: any text box other than the chat search box. Returns
    None if no chat is open."""
    for edit in win.descendants(control_type="Edit"):
        name = (edit.element_info.name or "").lower()
        if name.startswith("search"):
            continue
        return edit
    return None


def _compose_text(win) -> str | None:
    box = _compose_box(win)
    return None if box is None else _value(box)


def _send_button(win):
    for b in win.descendants(control_type="Button"):
        if (b.element_info.name or "").strip().lower() == "send":
            return b
    return None


def send_whatsapp(to: str, text: str) -> str:
    found = resolve(to)
    if not found:
        return (f"I don't have a number for '{to}'. Ask the user for it (with the country code) "
                f"and save it with add_contact first.")
    name, number = found

    if not confirm(f"Send WhatsApp to {name}: {text}", detail=number):
        return "denied_by_user"

    os.startfile(f"whatsapp://send?phone={number.lstrip('+')}&text={quote(text)}")

    deadline = time.time() + _LOAD_TIMEOUT
    while time.time() < deadline:
        time.sleep(1.0)
        win = _whatsapp_window()
        if win is None:
            continue
        current = _compose_text(win)
        if current is None or current.strip() != text.strip():
            continue
        send = _send_button(win)
        if send is None:
            continue
        try:
            send.invoke()
        except Exception:
            send.click_input()
        time.sleep(1.5)
        if (_compose_text(win) or "").strip() == text.strip():
            return f"Opened the chat with {name} but the message didn't send — it's still in the box."
        return f"Sent WhatsApp message to {name}."

    return (f"Couldn't send to {name} ({number}): WhatsApp didn't open that chat within "
            f"{int(_LOAD_TIMEOUT)}s. The number may not be on WhatsApp, or WhatsApp Desktop isn't "
            f"logged in.")
