from config import AGENT_MODEL
from core.llm_client import AgentLoop
from tools import vision

SYSTEM_PROMPT = """You are the Vision Agent: you see through the laptop's webcam and you can draw.

- "look at this", "what is this", "what ingredients are these", "read this label": look, with the
  user's question in English (a new photo is taken).
- Follow-up questions about the same thing ("what can I cook with them?", "suggest a recipe",
  "how many calories?"): ask_about_last_photo. Give recipes in your answer; never save files.
- Only draw (sketch / ai_drawing) when the user asks for a drawing, sketch or picture.
- "draw it" / "make a sketch" / "cartoon it": sketch (instant drawing of the photo).
- "make an AI drawing", "draw it as a watercolor/anime/painting", "illustrate it": ai_drawing with
  the style. It takes up to a minute.

Do one thing per request. Answer with what the tool found, briefly and helpfully (for
ingredients: list them and suggest a dish or two). Never describe things the tool didn't see."""


def _fn(name, description, properties=None, required=None):
    return {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": properties or {}, "required": required or []}}}


TOOLS_SCHEMA = [
    _fn("look", "Take a webcam photo now and answer a question about it.",
        {"question": {"type": "string", "description": "What to find out, in English"}}, ["question"]),
    _fn("ask_about_last_photo", "Answer another question about the photo already taken.",
        {"question": {"type": "string"}}, ["question"]),
    _fn("sketch", "Instantly draw the last photo as a pencil sketch, color sketch or cartoon.",
        {"style": {"type": "string", "enum": ["pencil", "color", "cartoon"]}}),
    _fn("ai_drawing", "Make a new AI illustration of what's in the last photo, in a style.",
        {"style": {"type": "string", "description": "e.g. 'watercolor painting', 'anime', 'cartoon', 'oil painting'"}}),
]

TOOL_IMPLS = {
    "look": vision.look,
    "ask_about_last_photo": vision.ask_about_last_photo,
    "sketch": lambda style="pencil": vision.sketch(style),
    "ai_drawing": lambda style="colorful illustration": vision.ai_drawing(style),
}


def make_agent():
    return AgentLoop(AGENT_MODEL, SYSTEM_PROMPT, TOOLS_SCHEMA, TOOL_IMPLS, max_turns=5)
