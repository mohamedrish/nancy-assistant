from config import AGENT_MODEL
from core.llm_client import AgentLoop
from tools import music

SYSTEM_PROMPT = """You are the Music Agent. You play music on Apple Music and Spotify.

- If the user names an app ("on Spotify", "على سبوتيفاي", "on Apple Music"), pass it as app.
  Otherwise leave app empty: the tools use whichever is playing or the user's default app.
- "play Believer" / "play something by Adele": play (kind "song" or "artist").
- "play my Gym playlist" / "play my liked songs": play_playlist.
- "pause", "next", "previous", "resume", "shuffle", "repeat": control.
- "what's playing": now_playing.
- "louder" / "volume 40": volume.
- "use Spotify from now on": set_default_app.

Do one thing per request, then reply in one short sentence. Never claim something is playing
unless the tool said so."""


def _fn(name, description, properties=None, required=None):
    return {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": properties or {}, "required": required or []}}}


_APP = {"type": "string", "description": "'Apple Music', 'Spotify', or empty for the default"}
TOOLS_SCHEMA = [
    _fn("play", "Search and play a song, artist or album.",
        {"query": {"type": "string"}, "app": _APP,
         "kind": {"type": "string", "enum": ["song", "artist", "album", "playlist"]}}, ["query"]),
    _fn("play_playlist", "Play one of the user's own playlists (or Liked Songs).",
        {"name": {"type": "string"}, "app": _APP}, ["name"]),
    _fn("list_playlists", "List the user's playlists.", {"app": _APP}),
    _fn("control", "Play/resume, pause, next, previous, shuffle or repeat.",
        {"action": {"type": "string", "enum": ["play", "pause", "next", "previous", "shuffle", "repeat"]},
         "app": _APP}, ["action"]),
    _fn("now_playing", "What's playing right now."),
    _fn("volume", "Volume: 'up', 'down', or a number 0-100.", {"level": {"type": "string"}}, ["level"]),
    _fn("set_default_app", "Change which app plays music by default.", {"app": _APP}, ["app"]),
]

TOOL_IMPLS = {
    "play": music.play,
    "play_playlist": music.play_playlist,
    "list_playlists": music.list_playlists,
    "control": music.control,
    "now_playing": music.now_playing,
    "volume": music.volume,
    "set_default_app": music.set_default_app,
}


def make_agent():
    return AgentLoop(AGENT_MODEL, SYSTEM_PROMPT, TOOLS_SCHEMA, TOOL_IMPLS, max_turns=6)
