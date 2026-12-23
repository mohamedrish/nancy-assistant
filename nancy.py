"""Nancy — voice-activated entry point.

Say "Nancy" to wake her up. She'll pop up her HUD, say "Yes?", listen to your request
(English or Arabic), run it through the same orchestrator as main.py, and speak the answer
back. She then keeps listening for more until you tell her she can go ("that's all").

Run this instead of main.py for the full voice + HUD experience:
    python nancy.py

When launched with pythonw (as autostart does) there is no console, so output goes to
logs/nancy.log instead.
"""

import sys
from pathlib import Path

LOG_FILE = Path(__file__).parent / "logs" / "nancy.log"

# Must run before any other import: under pythonw there's no console (sys.stdout is
# None), and importing pywebview silently replaces that with the Windows "nul" device,
# which would make this check fail and discard all output instead of logging it.
if sys.stdout is None or sys.stderr is None:
    LOG_FILE.parent.mkdir(exist_ok=True)
    sys.stdout = sys.stderr = open(LOG_FILE, "a", encoding="utf-8", buffering=1)
else:
    # Arabic text would crash printing on the default Windows console encoding.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import time  # noqa: E402
from datetime import datetime  # noqa: E402

import ollama  # noqa: E402
import webview  # noqa: E402

from agents.orchestrator import IGNORE, make_agent  # noqa: E402
from config import NANCY_IDLE_SECONDS  # noqa: E402
from core import display  # noqa: E402
from core.mode import SILENT, VOICE, get_mode, is_silent, set_mode  # noqa: E402
from core.guardrails import set_confirm_handler  # noqa: E402
from hud_window import Hud, create_hud_window  # noqa: E402
from voice.confirm import make_voice_confirm  # noqa: E402
from voice.phrases import is_dismissal, is_yes, mode_switch  # noqa: E402
from voice.audio_io import noise_floor, record_until_silence  # noqa: E402
from voice.stt import _get_command_model, transcribe  # noqa: E402
from voice.tts import _get_voice, speak  # noqa: E402
from voice.wake_word import _get_wake_model, listen_for_wake_word  # noqa: E402


def _wait_for_ollama(timeout: float = 180.0, interval: float = 3.0) -> bool:
    # Generous timeout: at Windows login, Ollama and Nancy start at the same time and
    # Ollama can take a while to come up.
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            ollama.list()
            return True
        except Exception:
            print("Waiting for Ollama to be ready...")
            time.sleep(interval)
    return False


def _warm_up():
    """Load every model up front so the first request isn't slowed by loading."""
    print("Loading voice models...")
    _get_wake_model()
    _get_command_model()
    _get_voice("en")
    noise_floor()


def _make_say(hud):
    """Speak in voice mode; in silent mode do nothing (the text is on the HUD)."""

    def say(text: str) -> None:
        if is_silent():
            return
        hud.set_state("speaking")
        speak(text, on_amplitude=hud.set_amplitude)

    return say


def run(window):
    hud = Hud(window)
    say = _make_say(hud)

    print("Checking Ollama is up...")
    if not _wait_for_ollama():
        print("Error: could not reach Ollama after 3 minutes. Make sure Ollama is installed "
              "and running, then restart nancy.py.", file=sys.stderr)
        return

    _warm_up()
    # "Are you sure?" questions (deleting files, sending messages, calls) are asked out
    # loud — there's no terminal to type "y" into when Nancy runs in the background.
    set_confirm_handler(make_voice_confirm(hud, say, record_until_silence, transcribe))

    def on_status(text, speak_it):
        hud.set_caption(text)
        if speak_it:
            say(text)
        hud.set_state("thinking")

    display.set_status_handler(on_status)
    orchestrator = make_agent()

    hud.set_mode(get_mode())
    print(f"Nancy is listening ({get_mode()} mode). Say 'Nancy' to begin.")

    while True:
        try:
            listen_for_wake_word()

            hud.clear_log()
            hud.set_mode(get_mode())
            hud.show()
            offer = _routine_offer()
            if offer:
                hud.add_line("nancy", offer["text"])
                say(offer["text"])
            else:
                say("Yes?")
            _converse(hud, orchestrator, say, offer)
        except Exception as e:
            print(f"Error in Nancy's loop: {e}", file=sys.stderr)
        hud.set_caption("")
        hud.set_state("idle")
        hud.hide()


def _routine_offer():
    """A habit that's due now, phrased as an offer (or None)."""
    try:
        from core import routine

        habit = routine.suggestion_now()
        if habit is None:
            return None
        routine.mark_offered(habit)
        task = habit["instruction"].rstrip(".")
        task = task[:1].lower() + task[1:]
        return {"habit": habit,
                "text": f"Yes? You usually ask me to {task} around this time. Want me to do it now?"}
    except Exception as e:
        print(f"Routine check failed: {e}", file=sys.stderr)
        return None


def _converse(hud, orchestrator, say, offer=None):
    """Stay with the user, request after request, until they say she can go (or
    nothing is said for NANCY_IDLE_SECONDS)."""
    history = None
    last_heard = time.time()

    while True:
        hud.set_state("listening")
        audio = record_until_silence(max_duration=20.0, no_speech_timeout=8.0,
                                     on_level=hud.set_amplitude)

        hud.set_state("thinking")
        text = transcribe(audio)
        if not text.strip():
            if NANCY_IDLE_SECONDS and time.time() - last_heard > NANCY_IDLE_SECONDS:
                print("No speech for a while; going back to sleep.")
                return
            continue
        print(f"You said: {text!r}")

        if offer is not None:
            pending, offer = offer, None
            if is_yes(text) and len(text.split()) <= 4:
                # Run the habit exactly as it was asked for before.
                text = pending["habit"]["instruction"]
                print(f"Routine accepted: {text}")

        if is_dismissal(text):
            say("Okay, call me if you need me.")
            return

        switch = mode_switch(text)
        if switch:
            set_mode(switch)
            hud.set_mode(switch)
            hud.add_line("you", text)
            note = ("Silent mode. I'll show everything as text."
                    if switch == SILENT else "Voice mode. I'll talk to you again.")
            hud.add_line("nancy", note)
            print(f"Switched to {switch} mode.")
            say(note)
            last_heard = time.time()
            continue

        display.take()  # drop anything left over from an ignored request
        display.take_image()
        try:
            reply, new_history = orchestrator.run(text, history)
        except Exception as e:
            print(f"Error handling request: {e}", file=sys.stderr)
            reply, new_history = "Sorry, something went wrong with that one.", history
        if reply.strip().lower().startswith(IGNORE):
            # Background talk, not meant for her: stay quiet and forget it.
            print("  (not meant for Nancy; ignored)")
            continue
        history = new_history
        last_heard = time.time()
        hud.add_line("you", text)
        print(f"Nancy: {reply}")

        hud.add_line("nancy", reply)
        image = display.take_image()
        if image:
            hud.add_image(image)
        panel = display.take()
        if panel:
            hud.add_line("panel", panel)
        hud.set_caption("")
        say(reply)
        last_heard = time.time()


def main():
    print(f"\n=== Nancy starting {datetime.now():%Y-%m-%d %H:%M:%S} ===")
    window = create_hud_window()
    webview.start(run, window)


if __name__ == "__main__":
    main()
