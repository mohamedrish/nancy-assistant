"""Send texts (iMessage/SMS) from the paired iPhone by driving Phone Link's Messages tab.

Phone Link has no API for sending texts, so this works its window through UI Automation:
New message -> type the number in "To" -> Enter -> put the text in the message box -> Send.
Send is only pressed after checking that the open conversation is with the right number
and that the message box holds exactly our text. If either check fails it stops without
sending."""

import re
import time

from core.guardrails import confirm
from tools.app_launch import PHONE_LINK, launch_uri_in_app
from tools.contacts import resolve


def _find_window():
    from pywinauto import Desktop

    for w in Desktop(backend="uia").windows():
        if w.window_text() == "Phone Link" and w.is_visible():
            return w
    return None


def _phone_link_window(timeout: float = 15.0):
    win = _find_window()
    if win is None:
        launch_uri_in_app("ms-phone:", PHONE_LINK)
        deadline = time.time() + timeout
        while win is None and time.time() < deadline:
            time.sleep(0.5)
            win = _find_window()
    if win is None:
        raise RuntimeError("Phone Link didn't open")
    return win


def _by_id(win, automation_id, control_type=None):
    for d in win.descendants(control_type=control_type) if control_type else win.descendants():
        if d.element_info.automation_id == automation_id:
            return d
    return None


def _wait_for(fn, timeout: float, interval: float = 0.4):
    deadline = time.time() + timeout
    while time.time() < deadline:
        result = fn()
        if result:
            return result
        time.sleep(interval)
    return None


def _is_connected(win) -> bool:
    status = _by_id(win, "ConnectivityStatusTextBlock")
    return bool(status) and (status.element_info.name or "").strip().lower() == "connected"


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def _conversation_is_with(pane, name: str, number: str) -> bool:
    """True if a conversation (not the blank "To" form) is open and its header names this
    number or contact. The header is the first text in the pane; for an existing thread the
    message box and Call button also carry the name."""
    if not _by_id(pane, "InputTextBox", "Edit"):
        return False
    to = _by_id(pane, "TextBox", "Edit")
    if to and to.element_info.name == "To":
        return False  # still on the new-message form: the number wasn't accepted
    labels = [t.element_info.name or "" for t in pane.descendants(control_type="Text")[:2]]
    box = _by_id(pane, "InputTextBox", "Edit")
    labels.append(box.element_info.name or "")
    call = _by_id(pane, "CallingFromMessagesDropDownButton")
    if call:
        labels.append(call.element_info.name or "")
    joined = " ".join(labels)
    # Phone Link may show the number with or without the country code, so compare the
    # last 9 digits (the subscriber part).
    if _digits(number)[-9:] in _digits(joined):
        return True
    return name.lower() in joined.lower()


def send_text(to: str, text: str) -> str:
    found = resolve(to)
    if not found:
        return (f"I don't have a number for '{to}'. Ask the user for it (with the country code) "
                f"and save it with add_contact first.")
    name, number = found

    if not confirm(f"Send a text to {name}: {text}", detail=number):
        return "denied_by_user"

    try:
        win = _phone_link_window()
        if not _is_connected(win):
            return "Phone Link isn't connected to the iPhone right now, so I couldn't send the text."

        tab = _by_id(win, "ChatNodeAutomationId", "TabItem")
        if tab:
            tab.select()
        new = _wait_for(lambda: _by_id(win, "NewMessageButton", "Button"), 5)
        if not new:
            return "Couldn't find Phone Link's New message button."
        new.invoke()

        def to_box():
            pane = _by_id(win, "ConversationPane", "Group")
            box = pane and _by_id(pane, "TextBox", "Edit")
            return box if box and box.element_info.name == "To" else None

        box = _wait_for(to_box, 5)
        if not box:
            return "Couldn't open a new message in Phone Link."
        win.set_focus()
        box.set_focus()
        # type_keys treats "+" as Shift, so escape it.
        box.type_keys(number.replace("+", "{+}"))
        if _digits(box.iface_value.CurrentValue) != _digits(number):
            box.iface_value.SetValue("")
            return "Couldn't type the number into Phone Link correctly, so I didn't send anything."
        box.type_keys("{ENTER}")

        pane = _wait_for(
            lambda: (lambda p: p if p and _conversation_is_with(p, name, number) else None)(
                _by_id(win, "ConversationPane", "Group")),
            8,
        )
        if not pane:
            return (f"Phone Link didn't open a conversation with {name} ({number}), so I didn't "
                    f"send anything.")

        msg = _by_id(pane, "InputTextBox", "Edit")
        msg.iface_value.SetValue(text)
        if (msg.iface_value.CurrentValue or "").strip() != text.strip():
            msg.iface_value.SetValue("")
            return "Couldn't put the message in Phone Link's text box, so I didn't send it."

        send = _wait_for(
            lambda: (lambda b: b if b and b.is_enabled() else None)(
                _by_id(pane, "SendMessageButton", "Button")),
            4,
        )
        if not send:
            return "Phone Link's Send button didn't become available; the message is still in the box."
        send.invoke()

        cleared = _wait_for(lambda: not (msg.iface_value.CurrentValue or "").strip(), 5)
        if not cleared:
            return f"Pressed Send for {name} but the message is still in the box — it may not have gone."
        return f"Sent a text to {name}."
    except Exception as e:
        return f"Couldn't send the text to {name} through Phone Link: {e}"
