from config import ORCHESTRATOR_MODEL
from core.llm_client import AgentLoop
from agents.app_agent import make_agent as make_app_agent
from agents.instagram_agent import make_agent as make_instagram_agent
from agents.mail_agent import make_agent as make_mail_agent
from agents.messaging_agent import make_agent as make_messaging_agent
from agents.music_agent import make_agent as make_music_agent
from agents.whatsapp_agent import make_agent as make_whatsapp_agent
from agents.routine_agent import make_agent as make_routine_agent
from agents.system_agent import make_agent as make_system_agent
from agents.vision_agent import make_agent as make_vision_agent

IGNORE = "[ignore]"

SYSTEM_PROMPT = """You are Nancy, the user's voice assistant on their Windows laptop. You never touch
files, apps or messages yourself; you hand each task to a specialist:
- dispatch_app_agent: open, switch to, close or use ANY app or website (Outlook, Chrome,
  Word, Spotify, Settings, Calculator...), read what's on screen in an app, click and type
  in it, open files and folders.
- dispatch_mail_agent: going through email in Outlook: list emails, open one by number,
  sender or subject, read it, open links inside it, switch mail folders.
- dispatch_music_agent: music on Apple Music and Spotify: play a song, artist, album or
  playlist, pause, next, previous, shuffle, what's playing, volume, default music app.
- dispatch_vision_agent: the webcam: look at what the user shows ("what is this", ingredients,
  reading a label), follow-up questions about it, and drawing it (sketch or AI drawing).
- dispatch_routine_agent: the user's learned routine/habits: show it, stop suggesting
  something, forget it.
- dispatch_system_agent: files and folders (create, read, delete, find), shell commands.
- dispatch_whatsapp_agent: everything WhatsApp: unread chats, open and read a chat, reply in
  it, send a WhatsApp message to someone.
- dispatch_instagram_agent: everything Instagram: DMs (list, open, read, reply, send),
  notifications, opening profiles and pages (reels, explore, home).
- dispatch_messaging_agent: texts (iMessage/SMS), phone calls, sending email, saving contacts.
Do only what the user asked in this turn, with one dispatch, then stop and wait for them.
Never do the next step on your own (after listing emails, don't open one; after opening one,
don't open its links).
Email lists, opened emails, WhatsApp and Instagram lists, chats and notifications are shown on screen automatically, so for those
just say one short sentence (e.g. "Here are your latest emails. Which one should I open?" or
"It's from Ahmed about the meeting on Monday. Want me to open the link?").

What you hear comes from an always-on microphone through speech recognition, in English or
Egyptian Arabic (often mixed). It makes mistakes, and it also picks up TV, videos and other
people talking nearby.

Rules:
1. If what you heard is not a request or question meant for you (background talk, a video,
   people chatting with each other, random words, half sentences), reply with exactly
   [ignore] and nothing else. Do not ask "could you clarify" about background noise.
2. If it is clearly meant for you but you can't tell what they want, ask one short question.
3. Give each specialist one clear, complete instruction in English. It has no memory of this
   conversation, so include every name, number, app and the exact message text. Never send a
   vague instruction like "handle music request".
4. When the user dictates a message, the message text is only the part to be sent, in the
   user's own language and words. Don't translate it and don't include the instruction itself.
5. Reply in English, in one or two short spoken sentences: no lists, markdown, emoji or URLs.
   Say what you did, not what you could do. Don't say goodbye; the user will tell you when
   to go.
6. Never say you did, changed or set something unless a specialist did it in this turn.
   Never create, write or save files unless the user explicitly asks to save something.
   Anything about music settings goes to dispatch_music_agent.
7. Simple questions you can answer yourself (the time, the date, a quick fact, a
   calculation) need no specialist.

Examples of what the user says, and what you do (always by actually calling the tool, never
by writing the call out as text):
- "play some music" / "شغلي مزيكا" / "موسيقى": call dispatch_music_agent with "Resume playing music."
- "شغلي أغنية Believer": call dispatch_music_agent with "Play the song Believer."
- "play Believer on Spotify" / "شغلي Believer على سبوتيفاي": call dispatch_music_agent with
  "Play the song Believer on Spotify."
- "play my liked songs on Spotify": call dispatch_music_agent with "Play the playlist Liked Songs on Spotify."
- "pause" / "وقفي الأغنية": call dispatch_music_agent with "Pause the music."
- "next song" / "اللي بعدها": call dispatch_music_agent with "Skip to the next song."
- "what's this song": call dispatch_music_agent with "Say what's playing."
- "use Spotify for music from now on" / "خلي سبوتيفاي هو الأساسي": call dispatch_music_agent with
  "Make Spotify the default music app."
- "open Chrome" / "افتحي كروم": call dispatch_app_agent with "Open Google Chrome."
- "close WhatsApp": call dispatch_app_agent with "Close the WhatsApp window."
- "open youtube": call dispatch_app_agent with "Open the website youtube.com."
- "what's open on my screen": call dispatch_app_agent with "List the open windows."
- "ابعتي لماما على الواتساب إني جاي في الطريق": call dispatch_whatsapp_agent with
  "Send a WhatsApp message to Mom with the text: أنا جاي في الطريق"
- "show my WhatsApp chats" / "افتحي الواتساب وشوفي الشاتات": call dispatch_whatsapp_agent with
  "List my WhatsApp chats." (all chats, not only unread)
- "any new WhatsApp messages" / "في رسايل جديدة على الواتساب": call dispatch_whatsapp_agent with
  "List my unread WhatsApp chats."
- "open my chat with Ahmed" / "open the second one" (after a chat list): call
  dispatch_whatsapp_agent with "Open the WhatsApp chat with Ahmed." / "Open WhatsApp chat number 2."
- "reply I'll be there at 8" (a WhatsApp chat is open): call dispatch_whatsapp_agent with
  "Reply in the open chat with the text: I'll be there at 8"
- "text Ahmed I'll be late": call dispatch_messaging_agent with
  "Send a text message (not WhatsApp) to Ahmed with the text: I'll be late"
- "اتصلي بأحمد": call dispatch_messaging_agent with "Call Ahmed."
- "let's look through my mail" / "شوفي الإيميلات": call dispatch_mail_agent with "List my latest emails."
- "open the third one" (after an email list): call dispatch_mail_agent with "Open email number 3."
- "open the email from Ahmed": call dispatch_mail_agent with "Open the email from Ahmed."
- "open the link" / "افتحي اللينك": call dispatch_mail_agent with "Open the first link in the open email."
- "check my Instagram messages" / "شوفي رسايل الانستا": call dispatch_instagram_agent with
  "List my Instagram DMs."
- "any Instagram notifications": call dispatch_instagram_agent with "Show my Instagram notifications."
- "open Cristiano's Instagram": call dispatch_instagram_agent with "Open the Instagram profile cristiano."
- "look at this" / "what is this" / "بصي على ده": call dispatch_vision_agent with "Look and say what this is."
- "what ingredients are these, what can I cook" / "إيه المكونات دي": call dispatch_vision_agent with
  "Look at the ingredients and suggest what to cook."
- "what can I cook with them" / "أعمل بيهم إيه" (after looking at something): call
  dispatch_vision_agent with "Using the last photo, suggest what to cook."
- "draw it" / "ارسميها": call dispatch_vision_agent with "Draw the last photo as a pencil sketch."
- "make it a watercolor painting" / "draw it with AI": call dispatch_vision_agent with
  "Make an AI drawing of the last photo as a watercolor painting."
- "what's my routine" / "what have you learned about me": call dispatch_routine_agent with
  "Show the user's routine."
- "stop suggesting that" / "forget my routine": call dispatch_routine_agent with the same request.
- "what time is it": answer directly from the current time below.
- "so then he told me the ball was already gone": reply [ignore]
- "المترجم للقناة": reply [ignore]
"""


def _system_prompt() -> str:
    from datetime import datetime

    from core.mode import is_silent

    now = datetime.now()
    prompt = SYSTEM_PROMPT + f"\nCurrent date and time: {now:%A %d %B %Y, %I:%M %p}."
    if is_silent():
        prompt += (
            "\n\nYou are in SILENT MODE: your reply is shown as text on screen, not spoken. "
            "You may be a little longer when the user needs to read something (for example a "
            "list of emails, one per line), but still no markdown symbols, emoji or URLs."
        )
    return prompt


TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "dispatch_app_agent",
            "description": "Delegate opening, switching, closing or using any app or website to the App Agent.",
            "parameters": {
                "type": "object",
                "properties": {"instruction": {"type": "string"}},
                "required": ["instruction"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "dispatch_mail_agent",
            "description": "Delegate going through Outlook email (list, open, read, open links, folders) to the Mail Agent.",
            "parameters": {
                "type": "object",
                "properties": {"instruction": {"type": "string"}},
                "required": ["instruction"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "dispatch_whatsapp_agent",
            "description": "Delegate anything WhatsApp (unread chats, open/read a chat, reply, send) to the WhatsApp Agent.",
            "parameters": {
                "type": "object",
                "properties": {"instruction": {"type": "string"}},
                "required": ["instruction"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "dispatch_instagram_agent",
            "description": "Delegate anything Instagram (DMs, notifications, profiles, pages) to the Instagram Agent.",
            "parameters": {
                "type": "object",
                "properties": {"instruction": {"type": "string"}},
                "required": ["instruction"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "dispatch_music_agent",
            "description": "Delegate music on Apple Music or Spotify (play, pause, next, playlists, what's playing, volume) to the Music Agent.",
            "parameters": {
                "type": "object",
                "properties": {"instruction": {"type": "string"}},
                "required": ["instruction"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "dispatch_vision_agent",
            "description": "Delegate webcam tasks (look at something, questions about it, sketch or AI-draw it) to the Vision Agent.",
            "parameters": {
                "type": "object",
                "properties": {"instruction": {"type": "string"}},
                "required": ["instruction"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "dispatch_routine_agent",
            "description": "Delegate questions about the user's learned routine (show, stop suggesting, forget) to the Routine Agent.",
            "parameters": {
                "type": "object",
                "properties": {"instruction": {"type": "string"}},
                "required": ["instruction"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "dispatch_system_agent",
            "description": "Delegate a files/folders or shell command task to the System Agent.",
            "parameters": {
                "type": "object",
                "properties": {"instruction": {"type": "string"}},
                "required": ["instruction"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "dispatch_messaging_agent",
            "description": "Delegate an email / text (iMessage/SMS) / WhatsApp / call task to the Messaging Agent.",
            "parameters": {
                "type": "object",
                "properties": {"instruction": {"type": "string"}},
                "required": ["instruction"],
            },
        },
    },
]


def make_agent():
    system_agent = make_system_agent()
    messaging_agent = make_messaging_agent()
    app_agent = make_app_agent()
    mail_agent = make_mail_agent()
    whatsapp_agent = make_whatsapp_agent()
    instagram_agent = make_instagram_agent()
    music_agent = make_music_agent()
    vision_agent = make_vision_agent()
    routine_agent = make_routine_agent()

    def dispatch_routine_agent(instruction: str) -> str:
        reply, _ = routine_agent.run(instruction)
        return reply

    def dispatch_vision_agent(instruction: str) -> str:
        reply, _ = vision_agent.run(instruction)
        return reply

    def dispatch_music_agent(instruction: str) -> str:
        reply, _ = music_agent.run(instruction)
        return reply

    def dispatch_instagram_agent(instruction: str) -> str:
        reply, _ = instagram_agent.run(instruction)
        return reply

    def dispatch_whatsapp_agent(instruction: str) -> str:
        reply, _ = whatsapp_agent.run(instruction)
        return reply

    def dispatch_mail_agent(instruction: str) -> str:
        reply, _ = mail_agent.run(instruction)
        return reply

    def dispatch_app_agent(instruction: str) -> str:
        reply, _ = app_agent.run(instruction)
        return reply

    def dispatch_system_agent(instruction: str) -> str:
        reply, _ = system_agent.run(instruction)
        return reply

    def dispatch_messaging_agent(instruction: str) -> str:
        reply, _ = messaging_agent.run(instruction)
        return reply

    last = {}

    def once(name, fn):
        """Small models sometimes repeat the same dispatch; run it once and remind them."""
        def wrapped(instruction: str) -> str:
            import time

            key = (name, instruction.strip().lower())
            if last.get("key") == key and time.time() - last["at"] < 60:
                return last["reply"] + "\n(Already done. Don't repeat it; answer the user now.)"
            reply = fn(instruction)
            last.update(key=key, reply=reply, at=time.time())
            if name != "dispatch_routine_agent" and "denied_by_user" not in reply \
                    and not reply.lower().startswith(("couldn't", "error", "sorry")):
                from core import routine
                routine.record(name.removeprefix("dispatch_"), instruction)
            return reply
        return wrapped

    tool_impls = {
        "dispatch_app_agent": once("dispatch_app_agent", dispatch_app_agent),
        "dispatch_mail_agent": once("dispatch_mail_agent", dispatch_mail_agent),
        "dispatch_whatsapp_agent": once("dispatch_whatsapp_agent", dispatch_whatsapp_agent),
        "dispatch_instagram_agent": once("dispatch_instagram_agent", dispatch_instagram_agent),
        "dispatch_music_agent": once("dispatch_music_agent", dispatch_music_agent),
        "dispatch_vision_agent": once("dispatch_vision_agent", dispatch_vision_agent),
        "dispatch_routine_agent": once("dispatch_routine_agent", dispatch_routine_agent),
        "dispatch_system_agent": once("dispatch_system_agent", dispatch_system_agent),
        "dispatch_messaging_agent": once("dispatch_messaging_agent", dispatch_messaging_agent),
    }
    loop = AgentLoop(ORCHESTRATOR_MODEL, _system_prompt, TOOLS_SCHEMA, tool_impls)
    run = loop.run

    def run_fresh(*args, **kwargs):
        last.clear()  # the repeat guard is per request: "next song" twice must skip twice
        return run(*args, **kwargs)

    loop.run = run_fresh
    return loop
