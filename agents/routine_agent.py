from config import AGENT_MODEL
from core import display, routine
from core.guardrails import confirm
from core.llm_client import AgentLoop

SYSTEM_PROMPT = """You are the Routine Agent. Nancy quietly learns the user's habits (what they ask
for, and when) and offers them at the usual time. You answer questions about that.

- "what's my routine" / "what have you learned about me": show_routine.
- "stop suggesting Spotify" / "don't suggest number 2": stop_suggesting.
- "forget my routine" / "delete what you learned": forget_routine.

Reply in one or two short sentences; the list is already on the user's screen."""


def _show():
    text = routine.describe()
    if text.startswith("Your routine"):
        display.show(text)
    return text


def _forget():
    if not confirm("Forget everything I've learned about your routine?", detail="state/routine.jsonl"):
        return "denied_by_user"
    return routine.forget_all()


def _fn(name, description, properties=None, required=None):
    return {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": properties or {}, "required": required or []}}}


TOOLS_SCHEMA = [
    _fn("show_routine", "List the habits Nancy has learned (what and at what time)."),
    _fn("stop_suggesting", "Never suggest one habit again.",
        {"which": {"type": "string", "description": "Its number from the list, or words from it"}}, ["which"]),
    _fn("forget_routine", "Erase everything learned about the routine (asks the user first)."),
]

TOOL_IMPLS = {"show_routine": _show, "stop_suggesting": routine.stop_suggesting, "forget_routine": _forget}


def make_agent():
    return AgentLoop(AGENT_MODEL, SYSTEM_PROMPT, TOOLS_SCHEMA, TOOL_IMPLS, max_turns=4)
