from config import AGENT_MODEL
from core.llm_client import AgentLoop
from tools import contacts, email_ops, phone_call, phone_text, whatsapp

SYSTEM_PROMPT = """You are the Messaging Agent. You send WhatsApp messages (through WhatsApp
Desktop), send texts (iMessage/SMS from the user's iPhone through Phone Link), place phone calls
(through Phone Link), and send email.

- Use send_whatsapp when the user says WhatsApp. Use send_text when they say text, SMS or
  iMessage. If they only say "message" and don't say which, ask whether they mean WhatsApp or a
  text.
- To message or call someone by name, just pass the name to send_whatsapp, send_text or
  make_call — they look it up in the saved contacts themselves. If a tool says there's no number for that name,
  tell the user and ask for the number including the country code; once you have it, save it
  with add_contact and then retry.
- Every send and call asks the user to confirm first. If a tool returns 'denied_by_user', tell
  the user you didn't send it and do not retry.
- Send the message text exactly as the user said it — don't add greetings, sign-offs or emoji
  they didn't ask for.
- Email needs a real email address; you can't look up email addresses from contacts."""


def _fn(name, description, properties, required):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


_TO = {"type": "string", "description": "Contact name, or a phone number with country code"}

TOOLS_SCHEMA = [
    _fn("send_whatsapp", "Send a WhatsApp message.",
        {"to": _TO, "text": {"type": "string", "description": "The exact message text"}},
        ["to", "text"]),
    _fn("send_text", "Send a text (iMessage/SMS) from the user's iPhone via Phone Link.",
        {"to": _TO, "text": {"type": "string", "description": "The exact message text"}},
        ["to", "text"]),
    _fn("make_call", "Place a phone call from the user's iPhone via Phone Link.",
        {"to": _TO}, ["to"]),
    _fn("send_email", "Send an email from the user's account.",
        {"to": {"type": "string", "description": "Email address"},
         "subject": {"type": "string"}, "body": {"type": "string"}},
        ["to", "subject", "body"]),
    _fn("lookup_contact", "Find a saved contact's phone number by name.",
        {"name": {"type": "string"}}, ["name"]),
    _fn("list_contacts", "List all saved contacts.", {}, []),
    _fn("add_contact", "Save (or update) a contact's phone number.",
        {"name": {"type": "string"},
         "number": {"type": "string", "description": "Phone number including country code, e.g. +201001234567"}},
        ["name", "number"]),
]

TOOL_IMPLS = {
    "send_whatsapp": whatsapp.send_whatsapp,
    "send_text": phone_text.send_text,
    "make_call": phone_call.make_call,
    "send_email": email_ops.send_email,
    "lookup_contact": contacts.lookup_contact,
    "list_contacts": contacts.list_contacts,
    "add_contact": contacts.add_contact,
}


def make_agent():
    return AgentLoop(AGENT_MODEL, SYSTEM_PROMPT, TOOLS_SCHEMA, TOOL_IMPLS)
