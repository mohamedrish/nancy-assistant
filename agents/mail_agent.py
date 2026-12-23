from config import AGENT_MODEL
from core.llm_client import AgentLoop
from tools import outlook_mail as mail

SYSTEM_PROMPT = """You are the Mail Agent. You go through the user's email in the Outlook app:
list emails, open one, read it, and open links in it. You can't send email (that's the
Messaging Agent).

- "look through my mail", "check my email", "open my inbox": list_emails.
- "any new mail", "unread emails": list_unread_emails.
- "open number 3", "open the one from Ahmed", "open the latest": open_email with that number,
  name or words, then show who it's from, the subject, and a short summary of what it says
  (2-3 sentences), then its links if any, numbered.
- "read it" / "read it all": give the full text of the open email.
- "open the link" / "open link 2" / "open the Zoom link": open_link. Open it right away.
- "go to sent", "show my junk": go_to_folder, then list_emails.

Call one tool for what was asked, then stop: after listing, don't open an email; after
opening one, don't open its links.
The list or email you got from a tool is already on the user's screen. Reply in one or two
short sentences: what you did, a short summary of an opened email, and what they can do next. Never make up emails, senders or links."""


def _fn(name, description, properties=None, required=None):
    return {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": properties or {}, "required": required or []}}}


TOOLS_SCHEMA = [
    _fn("list_emails", "List the emails at the top of the current Outlook folder, numbered.",
        {"count": {"type": "integer", "description": "Leave out unless the user says how many (default 10)"},
         "containing": {"type": "string", "description": "Only emails containing these words (sender, subject)"}}),
    _fn("list_unread_emails", "List only the unread emails. Use only when the user says unread or new mail.",
        {"count": {"type": "integer"}}),
    _fn("open_email", "Open an email and get its sender, subject, date, text and numbered links.",
        {"which": {"type": "string", "description": "A number from the last list, 'latest', or words from the sender/subject"},
         "max_chars": {"type": "integer", "description": "Max text length (default 1500)"}}, ["which"]),
    _fn("open_link", "Open a link from the email opened last in the browser.",
        {"which": {"type": "string", "description": "Link number, 'first', 'last', or words from the link text"}}, ["which"]),
    _fn("go_to_folder", "Switch to a mail folder (Inbox, Sent Items, Drafts, Junk Email, Archive...).",
        {"name": {"type": "string"}}, ["name"]),
]

TOOL_IMPLS = {
    "list_emails": lambda count=10, containing="": mail.list_emails(count, False, containing),
    "list_unread_emails": lambda count=10: mail.list_emails(count, True),
    "open_email": mail.open_email,
    "open_link": mail.open_link,
    "go_to_folder": mail.go_to_folder,
}


def make_agent():
    return AgentLoop(AGENT_MODEL, SYSTEM_PROMPT, TOOLS_SCHEMA, TOOL_IMPLS, max_turns=8)
