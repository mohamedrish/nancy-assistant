# Local Multi-Agent Assistant

A personal assistant made of three Claude-style tool-calling agents, running entirely on your own
machine via [Ollama](https://ollama.com) — no API key, no cloud, no per-token cost.

- **Orchestrator (Nancy)** — takes your request and delegates to one of the specialists below.
- **System Agent** — files, folders, shell/Python execution, launching apps, Apple Music.
- **Messaging Agent** — WhatsApp messages (through WhatsApp Desktop), texts and phone calls
  (through Phone Link on your iPhone), email (through Gmail), and a small contacts list.

Anything risky or irreversible asks you first: deleting a file/folder, overwriting a file, a
shell command that looks destructive, sending a WhatsApp message, placing a call, or changing a
saved contact. In the text CLI you type `y`; with Nancy (voice) she reads the question out loud,
shows it on the HUD, and waits for you to say yes or no. Silence or anything unclear counts as no.

## 1. Setup

```bash
pip install -r requirements.txt
copy .env.example .env
```

Edit `.env`:
- `ORCHESTRATOR_MODEL` / `AGENT_MODEL` — which Ollama model runs the agents (see **Model choice** below).
- `EMAIL_ADDRESS` / `EMAIL_APP_PASSWORD` — see **Email setup**.

## 2. Model choice — important

Your machine has an 8GB-VRAM GPU. A model that doesn't fully fit in VRAM gets split across
CPU+GPU by Ollama, and on this GPU that partial split reliably **crashes with a CUDA "illegal
memory access" error** when used with tool-calling (`qwen3.6`, 23GB, hit this in testing). Models
that fit **entirely** in VRAM run fine.

Recommended: **`qwen3:8b`** — small enough to fit fully in an 8GB GPU, and Qwen3 has solid native
tool-calling support in Ollama (verified during setup — see below). This is the default in
`.env.example`.

If you later want to use `qwen3.6` for its stronger reasoning, either:
- run it CPU-only (`OLLAMA_NUM_GPU=0 ollama serve`, but this will be noticeably slower), or
- wait for an Ollama/driver update that fixes partial-offload CUDA stability on your GPU, or
- try a smaller quantization of it if one becomes available.

## 3. Email setup (Gmail)

Email goes out through Gmail's SMTP server (this works for a Gmail account even if you read it
in the Outlook app — the server depends on the account, not the app).

1. Turn on 2-Step Verification for your Google account if it isn't already:
   https://myaccount.google.com/security
2. Create an App Password at https://myaccount.google.com/apppasswords (name it "Nancy").
3. Open `.env` and fill in `EMAIL_ADDRESS` (your Gmail address) and `EMAIL_APP_PASSWORD` (the
   16 letters Google shows you — spaces are fine). Never put your normal Google password here.
4. Check it works without sending anything: `python -m tools.email_ops` should say
   "Email is ready."
5. Restart Nancy (or `main.py`) so she picks up the new settings. Like everything else she
   sends, she reads the email back and asks you to confirm first.

For a personal outlook.com/hotmail.com account set `EMAIL_SMTP_HOST=smtp-mail.outlook.com`
instead; for a work/school Microsoft 365 account, `smtp.office365.com`.

## 4. WhatsApp, calls and contacts

These run from the laptop and need no setup on the phone:

- **WhatsApp** goes through **WhatsApp Desktop** (must be installed and logged in). Nancy opens
  the chat with your message already typed, checks the message box holds exactly that text, then
  presses Send.
- **Texts (iMessage/SMS)** go through **Phone Link's Messages tab**, sent from your iPhone. Say
  *"text Mom I'm on my way"*. Nancy only presses Send after checking the conversation is with the
  right number and the box holds exactly your text. If you just say "message", she'll ask whether
  you mean WhatsApp or a text.
- **Calls** go through **Phone Link** paired with your iPhone, so they come from your real number.
- Texts and calls need the iPhone connected in Phone Link (Bluetooth on, phone nearby); Nancy
  tells you if it isn't.
- **Contacts**: WhatsApp and calls need real numbers, so Nancy keeps a small address book in
  `contacts.json` (never shared, and ignored by git). Add people by just telling her, e.g.
  *"save Mom's number, plus 20 100 123 4567"*. Numbers must include the country code. If you ask
  her to message someone she doesn't know, she'll ask for the number.

## 5. Music (Apple Music)

Apple Music for Windows has no public API, so Nancy drives its window directly. She can:

- play a specific song: *"play Believer by Imagine Dragons"*
- play one of your playlists: *"play my Coldplay playlist"*
- tell you what's playing, and pause / skip / go back / change volume (these use the keyboard's
  media keys, so they work whatever app is playing)

The song and playlist automation depends on Apple Music's current layout and may need adjusting
after an Apple Music update.

## 6. Running it (text mode)

```bash
python main.py
```

Type requests like:
- "create a file called notes.txt on my Desktop with today's todo list"
- "play my Imagine Dragons playlist" / "pause the music" / "skip this song"
- "send Mom a WhatsApp saying I'll be home at 8"
- "email ahmed@example.com that the meeting moved to Monday"

Anything risky pauses with `[CONFIRMATION NEEDED] ...` — type `y` to allow it, anything else to
deny.

## Project layout

```
main.py                  text-based CLI entry point (no mic/HUD needed)
nancy.py                 voice + HUD entry point ("say Nancy")
config.py                reads .env
core/llm_client.py       generic Ollama tool-calling loop (AgentLoop)
core/guardrails.py       risky-action detection + confirm() (typed or spoken)
agents/orchestrator.py   top-level agent: dispatches to system/messaging agents
agents/system_agent.py   files, shell/python exec, apps, Apple Music
agents/messaging_agent.py WhatsApp, calls, email, contacts
tools/                   the actual implementations behind each tool
voice/                   wake word, speech-to-text, text-to-speech, spoken yes/no
hud/                     the animated popup UI (HTML/CSS/JS + Three.js)
hud_window.py            pywebview wrapper around hud/index.html
setup_autostart.py       opt-in: launch Nancy at Windows login
```

## 7. Nancy — voice + HUD

`python nancy.py` runs the full voice-activated experience instead of the text CLI:

- Say **"Nancy"** — she's listening in the background (via a local Whisper model,
  nothing is sent anywhere). Detection takes about a second.
- She pops up a small animated HUD and says **"Yes?"** — that's your cue to talk.
- Say your request in **English or Arabic**; she shows **Listening → Thinking → Speaking** and
  answers out loud using a local voice (Piper, `assets/en_US-amy-medium.onnx`). She
  understands Arabic but always answers in English; Arabic message text is shown on the HUD
  instead of being read out. (To let her speak Arabic, set `ARABIC_VOICE=ar-EG-SalmaNeural`
  in `.env` for Microsoft's online Egyptian voice, or `ARABIC_VOICE=offline` for a local one.)
- She then **stays open and keeps listening** for your next request — no need to say "Nancy"
  again. Tell her when you're done: *"that's all"*, *"you can go"*, *"thank you"*, *"goodbye"*,
  or in Arabic *"خلاص"*, *"شكراً"*, *"مع السلامة"*. As a safety net she also goes back to sleep
  after 5 minutes of silence (`NANCY_IDLE_SECONDS` in `.env`; `0` = never).

**App Agent** (any app in the Start menu, 136+ on this laptop): open, switch to,
minimize/maximize/close, read what's on screen, click buttons by name, type, press shortcuts,
open websites/files/folders, and play on Spotify (once installed). Clicking Send, Delete, Buy,
Pay and similar buttons always asks first.
Try: *"open Outlook"*, *"افتحي كروم"*, *"close WhatsApp"*, *"what's open"*, *"open youtube"*.

**Mail Agent** (the Outlook app, no password needed): *"let's look through my mail"* lists
your latest emails, numbered, on the HUD; *"open the second one"* / *"open the one from
Ahmed"* opens and summarizes it with its links; *"open the link"* / *"open link 2"* opens it in
the browser right away (web links only); *"any unread mail"*, *"go to sent"*. It reads the
emails Outlook shows on screen (about the top 10). Opening an email marks it read, as usual.

**WhatsApp Agent** (WhatsApp Desktop): *"show my WhatsApp chats"*, *"any new WhatsApp
messages?"*, *"open the second one"* / *"open my chat with Ahmed"* (shows the latest messages),
*"what did he say"*, *"reply I'll be there at 8"*, *"send Mom a WhatsApp saying..."*. Replies and
sends always ask first. Opening a chat marks it read, as usual.

**Instagram Agent** (the Instagram app): *"check my Instagram messages"*, *"open the first one"*,
*"reply ..."*, *"send Sara on Instagram ..."* (people with a recent conversation), *"any Instagram
notifications?"*, *"open Cristiano's profile"*, *"open reels"*. Sending always asks first.

**Music Agent** (Apple Music and Spotify): *"play Believer"*, *"play Believer on Spotify"*,
*"play something by Adele"*, *"play my Liked Songs on Spotify"*, *"play my Favourite Songs
playlist"*, *"pause"*, *"next"*, *"previous"*, *"shuffle"*, *"what's this song"*, *"louder"*,
*"Spotify volume 40"*. Without an app name she uses the app that's playing, else the default
(Apple Music). Change it by saying *"use Spotify for music from now on"*. Controls press each
app's own buttons, so they never hit the wrong app.

**Vision Agent** (the webcam): hold something up and say *"what is this?"*, *"what
ingredients are these, what can I cook?"* or *"read this label"*. She takes a photo (about 2 s)
and answers with the local `qwen2.5vl:3b` vision model; ask follow-ups about the same photo.
*"Draw it"* makes an instant pencil sketch (or *"color sketch"*, *"cartoon"*); *"make an AI
drawing of it as a watercolor"* draws a new illustration with SD-Turbo on the CPU (about a
minute the first time). Photos and drawings go to Pictures\Nancy and open in your photo
viewer; a thumbnail shows on the HUD.

**Routine Agent** (learns your habits): every finished request is noted, with its time, in
`state\routine.jsonl` on this laptop only. When you've asked for the same thing on 3 different
days at about the same time (within 45 minutes), she offers it when you wake her at that time:
*"Yes? You usually ask me to list your latest emails around this time. Want me to do it now?"*.
Say *"yes"* and she does it; say anything else and she just carries on. She never acts on her
own. Sends, replies, calls, deletions, file changes, webcam looks and music controls (pause,
next, volume) are never learned. Ask *"what's my routine?"*, *"stop suggesting that"*, or
*"forget my routine"* (she asks first).

**Two modes** (she remembers the last one you picked):
- **Voice mode**: she talks to you, as above.
- **Silent mode**: she never speaks. She does what you say and shows every answer or
  question as text on the HUD. You still talk to her, and say yes/no to confirmations.
- Switch by saying *"silent mode"* / *"اسكتي"* or *"voice mode"* / *"اتكلمي"*. The HUD's left
  panel shows the current mode.

To have Nancy start automatically every time you log in:

```bash
python setup_autostart.py           # turn on
python setup_autostart.py --remove  # turn off
```

This puts a `Nancy` shortcut in your Windows Startup folder that runs her silently via
`pythonw` (no console window). With no console, her output goes to **`logs/nancy.log`** —
look there first if she isn't responding after login.

**Notes:**
- She listens with your default Windows microphone (on this laptop: the built-in
  *Microphone Array*). If she misses you, run her in a terminal with debug output to see
  everything she hears:
  ```powershell
  $env:NANCY_DEBUG = "1"; python nancy.py
  ```
  Your speech should show up as `[wake] level=...` well above the `speech threshold`
  printed at startup. Raising the mic volume in **Settings → System → Sound → Input**
  helps if it's borderline.
- Pause videos/music playing out loud while you talk to her — background speech keeps
  her recording longer and can end up in what she transcribes.
- She speaks through your default output device (e.g. your earbuds when connected).
- Audio never leaves your laptop.
- **Voice files** (not in the repo, they're too big): download `en_US-amy-medium.onnx` from
  https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/amy/medium and put it in
  `assets/` next to its `.onnx.json`.
- If you want a different voice, grab another `.onnx` + `.onnx.json` pair from
  https://huggingface.co/rhasspy/piper-voices and point `voice/tts.py` at it.
- `main.py` (the text CLI) still works independently if you just want to type instead
  of talk, e.g. for quick debugging without a mic.

## Known limitations

- Song/playlist playback and WhatsApp sending work by driving those apps' windows, so an update
  to Apple Music or WhatsApp Desktop that changes their layout can break them until the
  automation is adjusted. Pause/skip/volume use media keys and aren't affected.
- Texts work by driving Phone Link's window (it has no API), so a Phone Link update can break
  them the same way. Phone Link for iPhone can't send to group chats or send photos.
- On iOS 26, Phone Link shows incoming texts as "Message temporarily unavailable", so Nancy
  can't read your texts — only send them.
- Local models are noticeably weaker and slower than a hosted frontier model at multi-step
  tool orchestration — expect to occasionally need to rephrase a request or nudge it along.
- Wake-word detection uses a small local Whisper model on overlapping 2-second windows
  rather than a dedicated wake-word engine, so it uses a little CPU continuously while
  Nancy runs. In testing it ignored room noise, keyboard clicks, other speech and
  sound-alikes like "fancy" and "Nathan."
- If you say "Nancy, open Notepad" in one breath, wait for her "Yes?" and repeat the
  request — she only starts recording your request after she answers.
- Your requests are transcribed by Whisper `large-v3-turbo` on the GPU (about a third of a
  second per sentence), sharing the 8GB card with `qwen3:8b` — it fits, but only just. If the
  language model starts crashing or slowing down, set `STT_DEVICE=cpu` in `.env` (about 7
  seconds per sentence) or `STT_MODEL=small` (faster, noticeably worse at Arabic).
- While she's open she hears everything in the room, so a video or other people talking can
  be taken as a request. Anything risky still needs your spoken yes.
