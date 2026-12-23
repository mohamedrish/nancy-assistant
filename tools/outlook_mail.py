"""Go through mail in the Outlook app (the new Outlook for Windows), the way you would by hand:
list what's in the inbox, open an email by its number or by words in it, read it, and open
links inside it.

Everything goes through the app's accessibility interface (UI Automation), so it works with
whatever account Outlook is signed in to and needs no password or API key. Sending mail is
not done here; that's the Messaging Agent's send_email, which always asks first."""

import os
import re
import time

from core import display
from tools import app_control as app

_TIME = re.compile(
    r"\s((?:Mon|Tue|Wed|Thu|Fri|Sat|Sun|Today|Yesterday)\s\d{1,2}:\d{2}\s?[AP]M|"
    r"\d{1,2}:\d{2}\s?[AP]M|\d{1,2}/\d{1,2}/\d{2,4}|(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s\d{1,2}/\d{1,2})\b"
)
_INVISIBLE = re.compile(r"[͏​-‏ - ⁠-⁯﻿­]")
_FLAGS = ("Unread", "Collapsed", "Expanded", "Flagged", "Pinned", "Has attachments", "Replied", "Forwarded")

_last_list: list[dict] = []   # what list_emails showed last, so "open number 3" works
_last_links: list[dict] = []  # links of the email opened last, so "open the second link" works


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", _INVISIBLE.sub("", text or "")).strip()


def _outlook():
    """Outlook's window, opening Outlook first if needed."""
    w = app._match_window("Outlook")
    if w is None:
        app.open_app("Outlook")
        for _ in range(20):
            time.sleep(1)
            w = app._match_window("Outlook")
            if w is not None:
                time.sleep(3)  # let the mail list load
                break
    if w is not None:
        try:
            w.set_focus()
        except Exception:
            pass
    return w


def _parse_item(name: str) -> dict:
    text = _clean(name)
    flags = []
    changed = True
    while changed:
        changed = False
        for f in _FLAGS:
            if text.startswith(f + " "):
                flags.append(f.lower())
                text = text[len(f) + 1:]
                changed = True
    m = _TIME.search(text)
    if m:
        head, when, preview = text[:m.start()], m.group(1), text[m.end():]
    else:
        head, when, preview = text[:120], "", ""
    return {"head": head.strip(" -"), "when": when, "preview": preview.strip(), "unread": "unread" in flags,
            "attachment": "has attachments" in flags}


def _mail_items(w):
    return [c for c in w.descendants(control_type="ListItem")
            if c.element_info.automation_id and len(c.element_info.name or "") > 20]


def list_emails(count: int = 10, only_unread: bool = False, containing: str = "") -> str:
    """The emails at the top of the current Outlook folder, numbered. Optionally only unread
    ones, or only those containing some words (a sender's name, a subject)."""
    global _last_list
    w = _outlook()
    if w is None:
        return "Couldn't open Outlook."
    shown, lines = [], []
    words = [x for x in containing.lower().split() if x]
    for c in _mail_items(w):
        item = _parse_item(c.element_info.name)
        haystack = (item["head"] + " " + item["preview"]).lower()
        if only_unread and not item["unread"]:
            continue
        if words and not all(x in haystack for x in words):
            continue
        item["id"] = c.element_info.automation_id
        shown.append(item)
        mark = "(unread) " if item["unread"] else ""
        lines.append(f"{len(shown)}. {mark}{item['head'][:110]}" + (f" - {item['when']}" if item["when"] else ""))
        if len(shown) >= count:
            break
    _last_list = shown
    if not shown:
        return "No emails match." if (only_unread or words) else "The mail list is empty."
    result = f"{len(shown)} emails (sender and subject):\n" + "\n".join(lines)
    display.show(result)
    return result


def _pick_item(w, which: str):
    which = which.strip().lower()
    items = _mail_items(w)
    num = re.fullmatch(r"(?:number\s*|#)?(\d+)(?:st|nd|rd|th)?", which)
    if num and _last_list:
        n = int(num.group(1))
        if 1 <= n <= len(_last_list):
            wanted = _last_list[n - 1]["id"]
            return next((c for c in items if c.element_info.automation_id == wanted), None)
    if num:
        n = int(num.group(1))
        return items[n - 1] if 1 <= n <= len(items) else None
    if which in ("latest", "newest", "first", "top", "last one", "most recent"):
        return items[0] if items else None
    words = which.split()
    for c in items:
        name = _clean(c.element_info.name).lower()
        if all(x in name for x in words):
            return c
    return None


def _reading_pane(w):
    """(from, subject, date, body Document) of the email shown in the reading pane."""
    info = {"from": "", "subject": "", "date": "", "to": ""}
    body = None
    for c in w.descendants():
        aid = c.element_info.automation_id or ""
        if aid.startswith("MSG_"):
            for key, suffix in (("from", "_FROM"), ("subject", "_SUBJECT"), ("date", "_DATETIME"), ("to", "_TO")):
                if aid.endswith(suffix) and not info[key]:
                    info[key] = _clean(c.element_info.name)
        elif aid.startswith("UniqueMessageBody") and body is None:
            body = c
    return info, body


def _link_url(link) -> str:
    try:
        return link.iface_value.CurrentValue or ""
    except Exception:
        try:
            return link.legacy_properties().get("Value", "") or ""
        except Exception:
            return ""


def open_email(which: str, max_chars: int = 1500) -> str:
    """Open an email and return who sent it, its subject, date, text and links.
    which: a number from the last list ('3'), 'latest', or words from the sender/subject."""
    global _last_links
    w = _outlook()
    if w is None:
        return "Couldn't open Outlook."
    item = _pick_item(w, which)
    if item is None:
        return f"No email matches '{which}'. List the emails first to see what's there."
    old_info, _ = _reading_pane(w)
    try:
        item.select()
    except Exception:
        item.click_input()
    info, body = old_info, None
    for _ in range(16):  # wait for the reading pane to show the new email
        time.sleep(0.4)
        info, body = _reading_pane(w)
        if body is not None and info != old_info:
            break
    if body is None:
        return "Opened it, but couldn't read the email's content."

    pieces, links = [], []
    for c in body.descendants():
        kind = c.element_info.control_type
        name = _clean(c.element_info.name)
        if kind == "Hyperlink":
            url = _link_url(c)
            if url and not any(l["url"] == url for l in links):
                links.append({"text": name[:80] or url, "url": url})
        elif kind == "Text" and name and (not pieces or pieces[-1] != name):
            pieces.append(name)
    _last_links = links
    text = " ".join(pieces)
    if len(text) > max_chars:
        text = text[:max_chars].rsplit(" ", 1)[0] + " ..."

    out = [f"From: {info['from']}", f"Subject: {info['subject']}", f"Date: {info['date']}", "", text or "(no text)"]
    screen = out[:4] + [(text[:500].rsplit(" ", 1)[0] + " ...") if len(text) > 500 else (text or "(no text)")]
    if links:
        out.append("")
        out.append(f"Links ({len(links)}):")
        for i, l in enumerate(links[:15], 1):
            host = re.sub(r"^\w+://([^/]+).*$", r"\1", l["url"])
            out.append(f"{i}. {l['text']} ({host})")
        screen += out[len(out) - min(len(links), 15) - 2:]
    display.show("\n".join(screen))
    return "\n".join(out)


def open_link(which: str) -> str:
    """Open a link from the email opened last, in the browser. which: its number ('2'),
    'first'/'last', or words from the link's text."""
    if not _last_links:
        return "No email with links is open. Open an email first."
    which = which.strip().lower()
    link = None
    num = re.fullmatch(r"(?:number\s*|#)?(\d+)(?:st|nd|rd|th)?", which)
    if num:
        n = int(num.group(1))
        link = _last_links[n - 1] if 1 <= n <= len(_last_links) else None
    elif which in ("first", "the link", "link", "it"):
        link = _last_links[0]
    elif which == "last":
        link = _last_links[-1]
    else:
        link = next((l for l in _last_links if which in l["text"].lower() or which in l["url"].lower()), None)
    if link is None:
        return f"No link matches '{which}'. The email has {len(_last_links)} links."
    if not re.match(r"^(https?|mailto):", link["url"], re.I):
        # file:, ms-*: and other schemes can run things on the laptop; only web links are opened.
        return f"That link isn't a web address ({link['url'][:40]}), so I didn't open it."
    os.startfile(link["url"])
    host = re.sub(r"^\w+://([^/]+).*$", r"\1", link["url"])
    return f"Opened the link '{link['text'][:60]}' ({host}) in your browser."


def _folder_name(c) -> str:
    """'Inbox selected 12 unread' -> 'Inbox'."""
    return re.sub(r"\s+(selected\b.*|\d+\s+unread.*|\[.*)$", "", _clean(c.element_info.name))


def go_to_folder(name: str) -> str:
    """Switch Outlook to a mail folder: Inbox, Sent Items, Drafts, Junk Email, Archive..."""
    w = _outlook()
    if w is None:
        return "Couldn't open Outlook."
    folders = [c for c in w.descendants(control_type="TreeItem") if c.element_info.name]
    wanted = name.lower().strip()
    aliases = {"sent": "sent items", "junk": "junk email", "spam": "junk email", "deleted": "deleted items",
               "trash": "deleted items", "bin": "deleted items"}
    wanted = aliases.get(wanted, wanted)
    for c in folders:
        label = _clean(c.element_info.name).lower()
        if label == wanted or label.startswith(wanted + " ") or label.startswith(wanted):
            try:
                c.select()
            except Exception:
                c.click_input()
            time.sleep(1.5)
            return f"Opened the {_folder_name(c)} folder."
    names = ", ".join(_folder_name(c) for c in folders[:14])
    return f"No folder called '{name}'. Folders: {names}"

