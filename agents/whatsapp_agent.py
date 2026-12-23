from config import AGENT_MODEL
from core.llm_client import AgentLoop
from tools import whatsapp_chats as wa
from tools.whatsapp import send_whatsapp

SYSTEM_PROMPT = """You are the WhatsApp Agent. You work in WhatsApp Desktop on the user's laptop.

- "any new WhatsApp messages" / "unread chats": list_unread_chats.
- "show my WhatsApp" / "my chats": list_chats.
- "open my chat with Ahmed" / "open number 2": open_chat (it also shows the latest messages).
- "what did he say" / "read it": read_chat.
- "reply ..." / "tell him ..." about the chat that's open: reply with only the message text,
  in the user's own words and language.
- "send a WhatsApp to Mom saying ...": send_whatsapp (a new message to a saved contact).

Do one thing per request, then stop. Lists and messages are already on the user's screen, so
reply in one or two short sentences: what you did and, for a chat, a short summary of the
latest messages. If a tool returns 'denied_by_user', say you didn't send it. Never make up
chats or messages."""


def _fn(name, description, properties=None, required=None):
    return {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": properties or {}, "required": required or []}}}


TOOLS_SCHEMA = [
    _fn("list_chats", "List the chats at the top of WhatsApp, numbered.",
        {"count": {"type": "integer", "description": "Leave out unless the user says how many"}}),
    _fn("list_unread_chats", "List only chats with unread messages. Only when the user says new or unread.",
        {"count": {"type": "integer"}}),
    _fn("open_chat", "Open a chat and show its latest messages.",
        {"which": {"type": "string", "description": "A number from the last list, or the contact/group name"}}, ["which"]),
    _fn("read_chat", "Read the latest messages in the open chat.",
        {"count": {"type": "integer", "description": "How many messages (default 10)"}}),
    _fn("reply", "Send a message in the chat that's open (the user is asked first).",
        {"text": {"type": "string"}}, ["text"]),
    _fn("send_whatsapp", "Send a new WhatsApp message to a saved contact (the user is asked first).",
        {"to": {"type": "string"}, "text": {"type": "string"}}, ["to", "text"]),
]

TOOL_IMPLS = {
    "list_chats": lambda count=10: wa.list_chats(count, False),
    "list_unread_chats": lambda count=10: wa.list_chats(count, True),
    "open_chat": wa.open_chat,
    "read_chat": lambda count=10: wa.read_chat(count),
    "reply": wa.reply,
    "send_whatsapp": send_whatsapp,
}


def make_agent():
    return AgentLoop(AGENT_MODEL, SYSTEM_PROMPT, TOOLS_SCHEMA, TOOL_IMPLS, max_turns=8)
