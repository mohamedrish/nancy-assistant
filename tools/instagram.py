"""Instagram through the Instagram app (instagram.com in an Edge app window): read and reply
to DMs, check notifications, and open profiles and pages.

Everything is read through the page's accessibility tree, the same way a screen reader
reads it. Sending always asks the user first."""

import re
import time

from core import display
from core.guardrails import confirm
from tools import app_control as app

_AGO = re.compile(r"\s*((?:a|an|\d+)\s+(?:second|minute|hour|day|week|month|year)s?\s+ago|now|just now|\d+[smhdw])\s*$", re.I)
_SECTIONS = {"new", "today", "yesterday", "this week", "this month", "earlier", "last 7 days", "last 30 days"}
_PAGES = {"home": "Home", "reels": "Reels", "messages": "Messages", "dms": "Messages", "inbox": "Messages",
          "search": "Search", "explore": "Explore", "notifications": "Notifications", "profile": "Profile"}

_last_dms: list[str] = []


def _clean(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[​-‏⁠-⁯﻿]", "", t or "")).strip()


def _window():
    w = app._match_window("Instagram")
    if w is None:
        app.open_app("Instagram")
        for _ in range(25):
            time.sleep(1)
            w = app._match_window("Instagram")
            if w is not None:
                break
    if w is None:
        return None
    try:
        if w.get_show_state() == 2:
            w.restore()
        w.set_focus()
    except Exception:
        pass
    for _ in range(15):  # wait for the page to load
        if _doc(w) is not None and _link(w, "Messages") is not None:
            break
        time.sleep(1)
    return w


def _doc(w):
    for d in w.descendants(control_type="Document"):
        return d
    return None


def _link(w, name):
    doc = _doc(w)
    if doc is None:
        return None
    for h in doc.descendants(control_type="Hyperlink"):
        label = _clean(h.element_info.name)
        # "Messages", or "Messages Messages" (text + icon) depending on the window's width
        if label == name or label == f"{name} {name}":
            return h
    return None


def _named_nodes(e, depth=0):
    """(control type, name, element) for everything named inside e, in reading order."""
    if depth > 30:
        return
    for c in e.children():
        name = _clean(c.element_info.name)
        if name:
            yield c.element_info.control_type, name, c
        yield from _named_nodes(c, depth + 1)


def _close_panel(w) -> bool:
    """Close an open side panel (Notifications, Search): while one is open, Instagram hides
    its menu links."""
    doc = _doc(w)
    if doc is None:
        return False
    for b in doc.descendants(control_type="Button"):
        if _clean(b.element_info.name) == "Close":
            try:
                b.invoke()
            except Exception:
                b.click_input()
            time.sleep(1.2)
            return True
    return False


def _go(w, page: str) -> bool:
    link = _link(w, page)
    if link is None and _close_panel(w):
        link = _link(w, page)
    if link is None:
        return False
    try:
        link.invoke()
    except Exception:
        link.click_input()
    time.sleep(2.5)
    return True


def open_page(name: str) -> str:
    """Open an Instagram page: Home, Reels, Messages, Search, Explore, Notifications, Profile."""
    w = _window()
    if w is None:
        return "Couldn't open Instagram."
    page = _PAGES.get(name.lower().strip(), name.strip().title())
    if page == "Profile":
        me = _my_username(w)
        return open_profile(me) if me else "Couldn't find your profile link."
    return f"Opened {page} on Instagram." if _go(w, page) else f"Instagram has no '{name}' page in its menu."


# --- DMs ------------------------------------------------------------------------------

def _conversations(w):
    doc = _doc(w)
    if doc is None:
        return []
    return [b for b in doc.descendants(control_type="Button") if _AGO.search(_clean(b.element_info.name))]


def _conv_parts(button) -> tuple[str, str, bool]:
    """(name and last message, time, unread) of an inbox row. The row is one label like
    "Ahmed You: see you tomorrow 2 hours ago"; the name and message can't always be told
    apart, so they're kept together."""
    full = _clean(button.element_info.name)
    m = _AGO.search(full)
    when = m.group(1) if m else ""
    head = full[:m.start()].strip() if m else full
    unread = bool(re.search(r"\bunread\b", full, re.I))
    head = re.sub(r"\bunread\b", "", head, flags=re.I).strip()
    return head, when, unread


def list_dms(count: int = 10) -> str:
    """The latest Instagram direct-message conversations, numbered."""
    global _last_dms
    w = _window()
    if w is None:
        return "Couldn't open Instagram."
    if not _go(w, "Messages"):
        return "Couldn't find Instagram's Messages page."
    convs = []
    for _ in range(8):
        convs = _conversations(w)
        if convs:
            break
        time.sleep(1)
    lines, names = [], []
    for b in convs[:count]:
        head, when, unread = _conv_parts(b)
        names.append(head)
        lines.append(f"{len(names)}. " + ("(unread) " if unread else "") + head[:90] +
                     (f" - {when}" if when else ""))
    _last_dms = names
    if not names:
        return "No Instagram conversations found."
    result = f"{len(names)} Instagram conversations:\n" + "\n".join(lines)
    display.show(result)
    return result


def _my_username(w) -> str:
    """Your own username: on the Messages page it's the text right above 'New message'."""
    doc = _doc(w)
    prev = ""
    for kind, name, _ in _named_nodes(doc):
        if kind == "Button" and name == "New message" and prev:
            return prev
        if kind == "Text":
            prev = name
    return ""


def _message_box(w):
    doc = _doc(w)
    if doc is None:
        return None
    for e in doc.descendants(control_type="Edit"):
        if _clean(e.element_info.name).lower().startswith("message"):
            return e
    return None


def open_dm(which: str) -> str:
    """Open a DM conversation: a number from the last list, or the person's name."""
    w = _window()
    if w is None:
        return "Couldn't open Instagram."
    num = re.fullmatch(r"(?:number\s*|#)?(\d+)(?:st|nd|rd|th)?", which.strip().lower())
    if num and not _last_dms:
        list_dms()
    if num:
        n = int(num.group(1))
        if not 0 < n <= len(_last_dms):
            return f"There's no conversation number {n}."
        name = _last_dms[n - 1]
    else:
        name = which.strip()
    if not _conversations(w):
        _go(w, "Messages")
        time.sleep(1.5)
    target = None
    for b in _conversations(w):
        head = _conv_parts(b)[0]
        if head == name or (not num and name.lower() in head.lower()):
            target, name = b, head
            break
    if target is None:
        return f"No recent Instagram conversation with '{name}'."
    try:
        target.invoke()
    except Exception:
        target.click_input()
    for _ in range(10):
        time.sleep(0.6)
        if _message_box(w) is not None:
            break
    return f"Opened the conversation with {name}.\n" + read_dm()


def read_dm(count: int = 10) -> str:
    """The latest messages in the open Instagram conversation."""
    w = _window()
    if w is None:
        return "Couldn't open Instagram."
    box = _message_box(w)
    if box is None:
        return "No Instagram conversation is open. Open one first."
    me = _my_username(w)
    # Walk the thread (the area around the message box): each message's text comes first,
    # then its "React to message from <user>" button says who sent it.
    area = box
    for _ in range(3):
        area = area.parent()
    messages, pending = [], None
    for kind, name, _ in _named_nodes(area):
        low = name.lower()
        if kind == "Group" and not low.startswith(("message actions", "thread", "conversation")) \
                and not _AGO.fullmatch(name) and not re.fullmatch(r"\d{1,2}:\d{2}( [ap]m)?", low):
            pending = name
        elif kind == "Text" and re.match(r"^(you sent|.+ sent an attachment|.+ sent a voice)", low):
            pending = name
        elif kind == "Button" and low.startswith("react to message from "):
            sender = name[len("react to message from "):]
            if pending:
                who = "You" if me and sender == me else sender
                messages.append(f"{who}: {pending[:300]}")
            pending = None
    title = _clean(_doc(w).element_info.name)
    result = "Latest messages" + (f" ({title})" if title else "") + ":\n" + \
             ("\n".join(messages[-count:]) if messages else "(no messages visible)")
    display.show(result)
    return result


def reply_dm(text: str) -> str:
    """Send a message in the open Instagram conversation (asks the user first)."""
    w = _window()
    if w is None:
        return "Couldn't open Instagram."
    box = _message_box(w)
    if box is None:
        return "No Instagram conversation is open. Open one first."
    title = _clean(_doc(w).element_info.name).replace("Instagram •", "").strip() or "this conversation"
    if not confirm(f"Send on Instagram to {title}: {text}", detail=title):
        return "denied_by_user"
    from pywinauto.keyboard import send_keys

    box.click_input()
    time.sleep(0.2)
    send_keys("^a", pause=0.05)
    send_keys("{DELETE}", pause=0.05)
    send_keys(app._escape_keys(text), with_spaces=True, pause=0.01)
    time.sleep(0.6)
    box = _message_box(w)
    typed = _clean(" ".join(k.element_info.name or "" for k in box.descendants())) or _clean(box.window_text())
    if _clean(text) not in typed and typed != _clean(text):
        box.click_input()
        send_keys("^a", pause=0.05)
        send_keys("{DELETE}", pause=0.05)
        return "The text didn't type in correctly, so I didn't send it and cleared the box."
    doc = _doc(w)
    send = next((b for b in doc.descendants(control_type="Button") if _clean(b.element_info.name).lower() == "send"), None)
    if send is not None:
        try:
            send.invoke()
        except Exception:
            send.click_input()
    else:
        send_keys("{ENTER}")
    time.sleep(1.0)
    return f"Sent to {title}."


def send_dm(to: str, text: str) -> str:
    """Send a DM to someone you've talked to recently."""
    opened = open_dm(to)
    if not opened.startswith("Opened"):
        return opened
    return reply_dm(text)


# --- notifications ------------------------------------------------------------------------

def notifications(count: int = 10) -> str:
    """Recent Instagram notifications: who liked, commented, followed..."""
    w = _window()
    if w is None:
        return "Couldn't open Instagram."
    if not _go(w, "Notifications"):
        return "Couldn't find Instagram's Notifications."
    items = []
    for _ in range(8):
        time.sleep(1)
        items = _read_notifications(w)
        if items:
            break
    _close_panel(w)
    if not items:
        return "No recent notifications."
    lines = [f"{i}. {x}" for i, x in enumerate(items[:count], 1)]
    result = "Instagram notifications:\n" + "\n".join(lines)
    display.show(result)
    return result


def _read_notifications(w) -> list[str]:
    """Each notification starts with someone's profile-picture link, then their name
    link(s), what they did, and how long ago. Links after the time (post thumbnails) are
    skipped until the next profile picture."""
    doc = _doc(w)
    items, users, action, started, collecting = [], [], "", False, False
    for kind, name, _ in _named_nodes(doc):
        low = name.lower()
        if kind == "Text" and low in _SECTIONS:
            started = True
            continue
        if not started:
            continue
        if kind == "Text" and low in ("suggested for you", "who to follow"):
            break
        if kind == "Hyperlink" and low.endswith("profile picture"):
            collecting, users, action = True, [], ""
        elif not collecting:
            continue
        elif kind == "Hyperlink" and not action and not name.startswith("@"):
            user = re.sub(r"\s+Verified$", "", name)
            if user not in users:
                users.append(user)
        elif kind == "Text" and not action and not re.fullmatch(r"\d+[smhdw]", low) and \
                re.search(r"liked|comment|follow|mention|tagged|replied|shared|reacted|story|post|request", low):
            action = name
        elif kind == "Group" and _AGO.fullmatch(name):
            if users and action:
                others = len(users) - 1
                who = users[0] + (f" and {others} other" + ("s" if others > 1 else "") if others else "")
                items.append(f"{who} {action} ({name})")
            collecting = False
    return items


# --- profiles ---------------------------------------------------------------------------

def open_profile(username: str) -> str:
    """Search Instagram for an account and open its profile."""
    w = _window()
    if w is None:
        return "Couldn't open Instagram."
    username = username.strip().lstrip("@")
    if not _go(w, "Search"):
        return "Couldn't find Instagram's Search."
    doc = _doc(w)
    box = None
    for _ in range(6):
        box = next((e for e in doc.descendants(control_type="Edit")
                    if "search" in _clean(e.element_info.name).lower()), None)
        if box is not None:
            break
        time.sleep(0.6)
        doc = _doc(w)
    if box is None:
        return "Couldn't find Instagram's search box."
    from pywinauto.keyboard import send_keys

    box.click_input()
    send_keys("^a", pause=0.05)
    send_keys("{DELETE}", pause=0.05)
    send_keys(app._escape_keys(username), with_spaces=True, pause=0.02)
    want = username.lower().replace(" ", "")
    for _ in range(10):
        time.sleep(0.8)
        doc = _doc(w)
        menu = set(_PAGES.values()) | {"Instagram", "Post", "More"}
        results = [h for h in doc.descendants(control_type="Hyperlink")
                   if not _clean(h.element_info.name).lower().endswith("profile picture")
                   and _clean(h.element_info.name).split(" ")[0] not in menu]
        exact = next((h for h in results if _clean(h.element_info.name).lower().split(" ")[0] == want), None)
        loose = next((h for h in results if want in _clean(h.element_info.name).lower().replace(" ", "")
                      and _clean(h.element_info.name) not in _PAGES.values()), None)
        target = exact or loose
        if target is not None:
            label = _clean(target.element_info.name)
            try:
                target.invoke()
            except Exception:
                target.click_input()
            time.sleep(2)
            return f"Opened {username}'s profile."
    send_keys("{ESC}")
    return f"Couldn't find an Instagram account called '{username}'."
