import os
import re
import threading
import time
from collections import deque

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel

from voice.audio_io import SAMPLE_RATE, noise_floor, normalize, peak_frame_rms, speech_threshold

# Close mishearings of "Nancy" that tiny.en sometimes produces.
_WAKE_PATTERN = re.compile(r"\b(nancy|nancie|nancey|nanci|nansi|nansy|nan see)\b")

_wake_model = None


def _get_wake_model():
    # CPU by default: this machine's CTranslate2/CUDA stack is unreliable (missing
    # cuBLAS DLLs), and the GPU is better reserved for the qwen3:8b orchestrator anyway.
    # tiny.en takes ~0.3s per 2s window on CPU, well under the hop interval.
    global _wake_model
    if _wake_model is None:
        _wake_model = WhisperModel("tiny.en", device="cpu", compute_type="int8")
    return _wake_model


# Someone introducing themselves or a video saying the name, not calling her.
_NOT_CALLING = re.compile(
    r"\b(i'?m|i am|this is|name is|named|called|with|and|brother|sister|miss|mrs|ms)\s+(nancy|nancie|nancey|nanci|nansi|nansy)\b"
)


def heard_wake_word(text: str) -> bool:
    """True only when the name is said on its own or as a short call ("Nancy",
    "hey Nancy", "Nancy, are you there?"), not inside a longer sentence that happens to
    contain it (TV, videos, people talking about someone called Nancy)."""
    t = text.lower()
    if not _WAKE_PATTERN.search(t) or _NOT_CALLING.search(t):
        return False
    words = re.findall(r"[a-z']+", t)
    return len(words) <= 5


def listen_for_wake_word(
    window_seconds: float = 2.0,
    hop_seconds: float = 0.6,
    debug: bool = os.getenv("NANCY_DEBUG") == "1",
) -> str:
    """Blocks until the wake word is heard, and returns what was transcribed.

    The mic records continuously into a ring buffer while overlapping windows are
    transcribed, so nothing said during transcription is lost and a word spoken
    across a window boundary still lands whole inside the next window.

    Set NANCY_DEBUG=1 to print everything she hears (useful if she misses the wake word)."""
    model = _get_wake_model()
    floor = noise_floor()
    threshold = speech_threshold()
    print(f"  [wake] noise floor={floor:.4f}, speech threshold={threshold:.4f}")

    window_samples = int(window_seconds * SAMPLE_RATE)
    buffer = deque(maxlen=window_samples)
    lock = threading.Lock()

    def on_audio(indata, frames, time_info, status):
        with lock:
            buffer.extend(indata[:, 0])

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", callback=on_audio):
        time.sleep(window_seconds)  # fill the buffer once before the first check
        while True:
            time.sleep(hop_seconds)
            with lock:
                audio = np.array(buffer, dtype="float32")

            level = peak_frame_rms(audio)
            if level < threshold:
                continue

            segments, _ = model.transcribe(
                normalize(audio), language="en", beam_size=1, vad_filter=False, initial_prompt="Nancy"
            )
            text = " ".join(seg.text for seg in segments).strip()
            if debug:
                print(f"  [wake] level={level:.4f} heard: {text!r}")

            if heard_wake_word(text):
                print(f"  [wake] woke up on: {text!r}")
                with lock:
                    buffer.clear()
                return text
