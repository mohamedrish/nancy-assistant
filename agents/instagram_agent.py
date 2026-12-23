from config import AGENT_MODEL
from core.llm_client import AgentLoop
from tools import instagram as ig

SYSTEM_PROMPT = """You are the Instagram Agent. You work in the Instagram app on the user's laptop.

- "check my Instagram messages" / "my DMs": list_dms.
- "open number 2" / "open my chat with Sara": open_dm (it also shows the latest messages).
- "what did she say": read_dm.
- "reply ..." in the open conversation: reply_dm with only the message text, in the user's
  own words and language.
- "send Sara on Instagram ...": send_dm (works for people with a recent conversation).
- "any Instagram notifications" / "who followed me": notifications.
- "open Cristiano's profile": open_profile with the username.
- "open reels" / "go home" / "open explore": open_page.

Do one thing per request, then stop. Lists and messages are already on the user's screen, so
reply in one or two short sentences. If a tool returns 'denied_by_user', say you didn't send
it. Never make up messages, people or notifications."""


def _fn(name, description, properties=None, required=None):
    return {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": properties or {}, "required": required or []}}}


_S = {"type": "string"}
TOOLS_SCHEMA = [
    _fn("list_dms", "List the latest Instagram direct-message conversations, numbered."),
    _fn("open_dm", "Open a DM conversation and show its latest messages.",
        {"which": {"type": "string", "description": "A number from the last list, or the person's name"}}, ["which"]),
    _fn("read_dm", "Read the latest messages in the open conversation."),
    _fn("reply_dm", "Send a message in the open conversation (the user is asked first).", {"text": _S}, ["text"]),
    _fn("send_dm", "Send a DM to someone with a recent conversation (the user is asked first).",
        {"to": _S, "text": _S}, ["to", "text"]),
    _fn("notifications", "Recent notifications: likes, comments, new followers."),
    _fn("open_profile", "Search for an account and open its profile.", {"username": _S}, ["username"]),
    _fn("open_page", "Open Home, Reels, Messages, Search, Explore, Notifications or Profile.",
        {"name": _S}, ["name"]),
]

TOOL_IMPLS = {
    "list_dms": lambda: ig.list_dms(),
    "open_dm": ig.open_dm,
    "read_dm": lambda: ig.read_dm(),
    "reply_dm": ig.reply_dm,
    "send_dm": ig.send_dm,
    "notifications": lambda: ig.notifications(),
    "open_profile": ig.open_profile,
    "open_page": ig.open_page,
}


def make_agent():
    return AgentLoop(AGENT_MODEL, SYSTEM_PROMPT, TOOLS_SCHEMA, TOOL_IMPLS, max_turns=8)
