from config import AGENT_MODEL
from core.llm_client import AgentLoop
from tools import app_control as app

SYSTEM_PROMPT = """You are the App Agent. You open, switch between, close and operate any app on
this Windows laptop, and open websites, files and folders.

How to work inside an app:
1. Open it (open_app) or bring it to the front (switch_to).
2. If you need to click or type something, call read_window first to see the real names of
   its buttons, fields and items. Never guess a name you haven't seen.
3. Then click, open_item, type_text or press_keys, using names exactly as read_window showed.
4. After an action that changes the screen, read_window again before the next step.

Rules:
- Do only what was asked, then stop and report in one short sentence. If the user will want to
  pick something next (an email, a file, a chat), list the choices briefly: at most 8, one per
  line, with the important part first.
- typing never presses Enter by itself. Only press Enter or a Send button when the user asked
  to send or submit something.
- Clicking Send, Delete, Buy, Pay, Submit and the like asks the user first. If a tool returns
  'denied_by_user', stop and say you didn't do it.
- Don't send messages through apps' windows: WhatsApp, texts, calls and email sending belong
  to the Messaging Agent. Reading and opening mail is fine.
- Music (Spotify, Apple Music) is the Music Agent's job, not yours.
- Closing a window is like clicking X: the app will still ask to save unsaved work."""


def _fn(name, description, properties=None, required=None):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties or {}, "required": required or []},
        },
    }


_S = {"type": "string"}
_WIN = {"type": "string", "description": "App or window name, e.g. 'Outlook' or 'Chrome'"}

TOOLS_SCHEMA = [
    _fn("open_app", "Open an installed app by name (or bring it to the front if it's already open).",
        {"name": _S}, ["name"]),
    _fn("list_apps", "List installed apps, optionally filtered by a word in their name.",
        {"query": _S}),
    _fn("open_website", "Open a web address in the default browser.", {"url": _S}, ["url"]),
    _fn("open_path", "Open a file or folder with its default app (~/Desktop etc. are understood).",
        {"path": _S}, ["path"]),
    _fn("list_open_windows", "List the titles of all open windows."),
    _fn("switch_to", "Bring an open app's window to the front.", {"name": _WIN}, ["name"]),
    _fn("window_action", "Minimize, maximize, restore or close an app's window.",
        {"name": _WIN, "action": {"type": "string", "enum": ["minimize", "maximize", "restore", "close"]}},
        ["name", "action"]),
    _fn("read_window", "See what's in an app's window: its buttons, fields, list items and text.",
        {"name": _WIN}, ["name"]),
    _fn("click", "Click a button, link, tab, menu item or list item by its visible name.",
        {"window": _WIN, "control": {"type": "string", "description": "The control's name as read_window showed it"}},
        ["window", "control"]),
    _fn("open_item", "Open (double-click) a list item such as an email, file or chat.",
        {"window": _WIN, "item": {"type": "string", "description": "Part of the item's name as read_window showed it"}},
        ["window", "item"]),
    _fn("type_text", "Type text into a named field of an app, or where the cursor is. Never presses Enter.",
        {"window": _WIN, "text": _S, "field": {"type": "string", "description": "Optional field name from read_window"}},
        ["window", "text"]),
    _fn("press_keys", "Press keys or shortcuts, e.g. 'ctrl+s', 'enter', 'ctrl+shift+t', 'down down enter'.",
        {"keys": _S, "window": _WIN}, ["keys"]),
]

TOOL_IMPLS = {
    "open_app": app.open_app,
    "list_apps": app.list_apps,
    "open_website": app.open_website,
    "open_path": app.open_path,
    "list_open_windows": app.list_open_windows,
    "switch_to": app.switch_to,
    "window_action": app.window_action,
    "read_window": app.read_window,
    "click": app.click,
    "open_item": app.open_item,
    "type_text": app.type_text,
    "press_keys": app.press_keys,
}


def make_agent():
    return AgentLoop(AGENT_MODEL, SYSTEM_PROMPT, TOOLS_SCHEMA, TOOL_IMPLS, max_turns=12)
