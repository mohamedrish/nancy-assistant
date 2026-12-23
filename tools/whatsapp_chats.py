"""Read and reply to WhatsApp chats in WhatsApp Desktop: list chats (all or unread), open a
chat, read its latest messages, and reply in the open chat.

WhatsApp Desktop is a web page inside an app window, and its accessibility tree repeats
itself many times over, so instead of searching the whole window (slow) this walks down
from the page's root to the few parts it needs: the "Chat list" grid, the open chat's
message list and its "Type a message to ..." box.

Sending a new message to a contact is tools/whatsapp.py (send_whatsapp)."""

import re
import time

from core import display
from core.guardrails import confirm
from tools import app_control as app

_TIME = re.compile(
    r"\s*(\d{1,2}:\d{2}\s?[ap]\.?m\.?|yesterday|today|monday|tuesday|wednesday|thursday|friday|"
    r"saturday|sunday|\d{1,2}/\d{1,2}/\d{2,4})$", re.I)
_MSG_TIME = re.compile(r"\s*\d{1,2}:\d{2}\s?[ap]\.?m\.?(\s+(read|delivered|sent|pending|edited))*\s*$", re.I)
_INVISIBLE = re.compile(r"[​-‏ - ⁠-⁯﻿]")

_last_chats: list[str] = []


def _clean(t: str) -> str:
    return re.sub(r"\s+", " ", _INVISIBLE.sub("", t or "")).strip()


def _window():
    w = app._match_window("WhatsApp")
    if w is None:
        app.open_app("WhatsApp")
        for _ in range(20):
            time.sleep(1)
            w = app._match_window("WhatsApp")
            if w is not None:
                time.sleep(4)
                break
    if w is not None:
        try:
            if w.get_show_state() == 2:
                w.restore()
            w.set_focus()
        except Exception:
            pass
    return w


def _find(e, kind, name=None, starts=None, depth=0):
    """Depth-first search through children (much faster than descendants() here)."""
    if depth > 25:
        return None
    for c in e.children():
        info = c.element_info
        if info.control_type == kind and (name is None or info.name == name) and \
                (starts is None or (info.name or "").startswith(starts)):
            return c
        found = _find(c, kind, name, starts, depth + 1)
        if found is not None:
            return found
    return None


def _page(w):
    """WhatsApp's page, once its chat list is readable. Right after WhatsApp is focused, or
    while a search is showing, the chat list is briefly missing from the accessibility tree;
    wait for it, pressing Escape once to close any search."""
    page = None
    for attempt in range(6):
        for c in w.descendants(control_type="Document"):
            page = c
            break
        if page is not None and _find(page, "DataGrid", "Chat list") is not None:
            return page
        if attempt == 2:
            from pywinauto.keyboard import send_keys
            send_keys("{ESC}")
        time.sleep(0.7)
    return page


def _chat_rows(page):
    grid = _find(page, "DataGrid", "Chat list")
    return grid.children() if grid is not None else []


def _row_title(row) -> tuple[str, str, str]:
    """(chat name, time, preview) of a chat-list row."""
    full = _clean(row.element_info.name)
    head = ""
    inner = _find(row, "DataItem")
    while inner is not None:
        name = _clean(inner.element_info.name)
        if name and name != full:
            head = name
            break
        inner = _find(inner, "DataItem")
    m = _TIME.search(head)
    chat, when = (head[:m.start()], m.group(1)) if m else (head, "")
    preview = full[len(head):].strip() if head and full.startswith(head) else ""
    return chat.strip() or full[:40], when, preview


def _click_row(row):
    target = _find(row, "DataItem") or row
    inner = _find(target, "DataItem") or target
    inner.click_input()


def _filter(page, label: str):
    """Click the chat-list filter button (All / Unread / Favourites / Groups)."""
    for c in _walk_buttons(page):
        name = _clean(c.element_info.name)
        if name == label or name.startswith(label + " "):
            try:
                c.invoke()
            except Exception:
                c.click_input()
            time.sleep(1.0)
            return True
    return False


def _walk_buttons(e, depth=0):
    if depth > 12:
        return
    for c in e.children():
        if c.element_info.control_type == "Button":
            yield c
        yield from _walk_buttons(c, depth + 1)


def list_chats(count: int = 10, only_unread: bool = False) -> str:
    """The chats at the top of WhatsApp, numbered (only unread ones if asked)."""
    global _last_chats
    w = _window()
    page = _page(w) if w else None
    if page is None:
        return "Couldn't open WhatsApp."
    if only_unread and not _filter(page, "Unread"):
        return "Couldn't find WhatsApp's Unread filter."
    try:
        lines, names = [], []
        for row in _chat_rows(page)[:count]:
            chat, when, preview = _row_title(row)
            names.append(chat)
            lines.append(f"{len(names)}. {chat}" + (f" - {when}" if when else "") +
                         (f": {preview[:70]}" if preview else ""))
    finally:
        if only_unread:
            _filter(page, "All")
    _last_chats = names
    if not names:
        return "No unread chats." if only_unread else "No chats found."
    result = (f"{len(names)} unread chats:\n" if only_unread else f"{len(names)} latest chats:\n") + "\n".join(lines)
    display.show(result)
    return result


def _search_box(page):
    return _find(page, "Edit", starts="Search")


def _clear_search(page):
    """Escape clears WhatsApp's search (while a search is showing, the search box itself
    often isn't visible to UI Automation, so it can't be cleared by selecting its text)."""
    from pywinauto.keyboard import send_keys

    for _ in range(2):
        send_keys("{ESC}")
        time.sleep(0.5)
    time.sleep(0.8)


def open_chat(which: str) -> str:
    """Open a chat: a number from the last list, or a contact/group name."""
    w = _window()
    page = _page(w) if w else None
    if page is None:
        return "Couldn't open WhatsApp."
    which = which.strip()
    num = re.fullmatch(r"(?:number\s*|#)?(\d+)(?:st|nd|rd|th)?", which.lower())
    if num:
        n = int(num.group(1))
        if not _last_chats:
            list_chats(max(10, n))
        if not 0 < n <= len(_last_chats):
            return f"There's no chat number {n} in the list."
        name = _last_chats[n - 1]
    else:
        name = which

    def matching_row():
        for row in _chat_rows(page):
            chat, _, _ = _row_title(row)
            if chat.lower() == name.lower() or name.lower() in chat.lower():
                return row, chat
        return None, None

    row, chat = matching_row()
    searched = False
    if row is None:  # not on screen: search for it
        box = _search_box(page)
        if box is None:
            return f"No chat called '{name}' on screen."
        box.click_input()
        from pywinauto.keyboard import send_keys
        send_keys("^a{BACKSPACE}", pause=0.02)
        send_keys(app._escape_keys(name), with_spaces=True, pause=0.02)
        searched = True
        time.sleep(1.5)
        row, chat = matching_row()
        if row is None:
            rows = _chat_rows(page)
            if rows:
                row = rows[0]
                chat = _row_title(row)[0]
    if row is None:
        if searched:
            _clear_search(page)
        return f"No WhatsApp chat matches '{name}'."
    _click_row(row)
    time.sleep(1.5)
    if searched:
        _clear_search(page)  # the chat stays open
    return f"Opened the chat with {chat}.\n" + read_chat(show=True)


def _open_chat_parts(w):
    """(message box, name of the open chat, message list) or Nones."""
    page = _page(w)
    box = _find(page, "Edit", starts="Type a message") if page else None
    if box is None:
        return None, None, None
    chat = _clean(box.element_info.name)[len("Type a message to "):] or "this chat"
    # The message list: the group with the most message rows (DataItems), outside the chat list.
    best, best_n = None, 0

    def search(e, depth=0):
        nonlocal best, best_n
        if depth > 22:
            return
        for c in e.children():
            info = c.element_info
            if info.control_type == "DataGrid":
                continue  # the chat list
            n = sum(1 for k in c.children() if k.element_info.control_type == "DataItem")
            if info.control_type == "Group" and n > best_n:
                best, best_n = c, n
            search(c, depth + 1)

    search(page)
    area = best
    return box, chat, area


def _nodes(e, depth=0):
    """(control type, name) of everything inside e, in order, a few levels deep."""
    if depth > 6:
        return
    for c in e.children():
        yield c.element_info.control_type, _clean(c.element_info.name)
        yield from _nodes(c, depth + 1)


def _message_text(item, chat: str) -> tuple[str, str]:
    """(who, text) for one message row."""
    who, text, has_image = chat, "", False
    for kind, name in _nodes(item):
        if kind == "Group" and name.endswith(":") and len(name) < 60 and who == chat:
            who = name[:-1]
        elif kind == "Hyperlink" and name and not text:
            text = name
        elif kind == "Button" and name and not text:
            stripped = _MSG_TIME.sub("", name).strip()
            if stripped and not re.match(r"^(reaction|view reactions|forward)", stripped, re.I):
                text = stripped
        elif kind == "Image":
            has_image = True
    if not text and has_image:
        text = "(photo or sticker)"
    return who, text


def read_chat(count: int = 10, show: bool = False) -> str:
    """The latest messages in the open WhatsApp chat."""
    w = _window()
    if w is None:
        return "Couldn't open WhatsApp."
    box, chat, area = _open_chat_parts(w)
    if box is None:
        return "No chat is open in WhatsApp. Open one first."
    if area is None:
        return f"The chat with {chat} is open, but I couldn't read its messages."
    lines = []
    for item in [c for c in area.children() if c.element_info.control_type == "DataItem"][-count:]:
        who, text = _message_text(item, chat)
        if text:
            lines.append(f"{who}: {text[:300]}")
    result = f"Latest messages with {chat}:\n" + ("\n".join(lines) if lines else "(no messages visible)")
    display.show(result)
    return result


def _send_button(page):
    for b in _walk_buttons(page, depth=-10):
        if _clean(b.element_info.name).lower() == "send":
            return b
    return None


def _box_text(box) -> str:
    """What's typed in the message box. Read from the box's inner text, because its Value
    scrambles the order of mixed Arabic and English."""
    return _clean(" ".join(k.element_info.name or "" for k in box.children()))


def _clear_box(box):
    from pywinauto.keyboard import send_keys

    box.click_input()
    time.sleep(0.2)
    send_keys("^a", pause=0.05)
    time.sleep(0.15)
    send_keys("{DELETE}", pause=0.05)
    time.sleep(0.3)


def reply(text: str) -> str:
    """Send text in the WhatsApp chat that's open (asks the user first)."""
    w = _window()
    if w is None:
        return "Couldn't open WhatsApp."
    box, chat, _ = _open_chat_parts(w)
    if box is None:
        return "No chat is open in WhatsApp. Open one first."
    if not confirm(f"Reply to {chat} on WhatsApp: {text}", detail=chat):
        return "denied_by_user"

    from pywinauto.keyboard import send_keys
    _clear_box(box)
    send_keys(app._escape_keys(text), with_spaces=True, pause=0.01)
    time.sleep(0.6)
    box, _, _ = _open_chat_parts(w)
    if _box_text(box) != _clean(text):
        _clear_box(box)
        return "The text didn't type in correctly, so I didn't send it and cleared the box."
    page = _page(w)
    send = _send_button(page)
    if send is not None:
        try:
            send.invoke()
        except Exception:
            send.click_input()
    else:
        send_keys("{ENTER}")
    time.sleep(1.0)
    return f"Replied to {chat}."
