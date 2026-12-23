"""Nancy's voice.

English is spoken by a local Piper voice. Speaking Arabic is off by default (see
ARABIC_VOICE in config.py); when on, it uses Microsoft's free online Egyptian voice (the
text is sent to Microsoft), or a local Piper Arabic voice if that can't be reached.
"""

import asyncio
import io
import re
import time
from pathlib import Path

import numpy as np
import sounddevice as sd
from piper.voice import PiperVoice

from config import ARABIC_VOICE

_ASSETS = Path(__file__).parent.parent / "assets"
_PIPER_FILES = {"en": "en_US-amy-medium.onnx", "ar": "ar_JO-kareem-medium.onnx"}

_voices = {}


def _get_voice(lang: str = "en") -> PiperVoice:
    if lang not in _voices:
        model = _ASSETS / _PIPER_FILES[lang]
        _voices[lang] = PiperVoice.load(str(model), config_path=f"{model}.json")
    return _voices[lang]


_EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF‍️⭐⭕←-⇿]+"
)
_ARABIC = r"؀-ۿ"


def clean_for_speech(text: str) -> str:
    """Strip markdown, emoji and URLs that the model writes for a screen but that
    sound wrong (or get skipped awkwardly) when read aloud."""
    text = _EMOJI.sub("", text)
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)        # code blocks
    text = re.sub(r"`([^`]*)`", r"\1", text)                        # inline code
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)            # [label](url)
    text = re.sub(r"https?://\S+", "a link", text)
    text = re.sub(r"(\*\*|__|\*|_)(.+?)\1", r"\2", text)            # bold / italic
    text = re.sub(r"^\s*#{1,6}\s*", "", text, flags=re.MULTILINE)   # headings
    text = re.sub(r"^\s*([-*•]|\d+[.)])\s+", "", text, flags=re.MULTILINE)  # list markers
    text = re.sub(r"\s*\n\s*", ". ", text.strip())
    text = re.sub(r"([.!?:;,؟،])(\s*\.)+", r"\1", text)             # ". ." / ":." left by joins
    return re.sub(r"\s{2,}", " ", text).strip()


def split_by_language(text: str) -> list[tuple[str, str]]:
    """Split text into ("en" | "ar", chunk) pieces so each is read by the right voice.
    A mostly-Arabic sentence stays whole (the Arabic voice can say the odd English
    name); an English sentence quoting Arabic is split around the quote."""
    arabic = len(re.findall(f"[{_ARABIC}]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if arabic == 0:
        return [("en", text)]
    if arabic >= latin:
        return [("ar", text)]

    pieces = []
    # an Arabic run: Arabic words plus the spaces/digits/punctuation between them
    for m in re.finditer(f"[{_ARABIC}][{_ARABIC}\\s\\d.,!]*[{_ARABIC}؟.!]|[{_ARABIC}]|[^{_ARABIC}]+", text):
        chunk = m.group().strip()
        if not re.search(r"\w", chunk):
            continue
        lang = "ar" if re.search(f"[{_ARABIC}]", chunk) else "en"
        if pieces and pieces[-1][0] == lang:
            pieces[-1] = (lang, f"{pieces[-1][1]} {chunk}")
        else:
            pieces.append((lang, chunk))
    return pieces


def _piper(text: str, lang: str):
    chunks = list(_get_voice(lang).synthesize(text))
    if not chunks:
        return None
    audio = np.concatenate([c.audio_float_array for c in chunks]).astype("float32")
    return audio, chunks[0].sample_rate


def _online_arabic(text: str):
    """Synthesize with Microsoft's online neural voice; returns (audio, sample_rate)."""
    import av
    import edge_tts

    async def fetch() -> bytes:
        data = bytearray()
        async for part in edge_tts.Communicate(text, ARABIC_VOICE).stream():
            if part["type"] == "audio":
                data.extend(part["data"])
        return bytes(data)

    mp3 = asyncio.run(asyncio.wait_for(fetch(), timeout=12))
    rate = 24000
    resampler = av.AudioResampler(format="flt", layout="mono", rate=rate)
    frames = []
    with av.open(io.BytesIO(mp3)) as container:
        for frame in container.decode(audio=0):
            for out in resampler.resample(frame):
                frames.append(out.to_ndarray().reshape(-1))
    if not frames:
        raise RuntimeError("no audio returned")
    return np.concatenate(frames).astype("float32"), rate


_online_failed_at = 0.0


def _arabic(text: str):
    global _online_failed_at
    # After a failure, don't make every sentence wait for a timeout: stay offline a minute.
    if ARABIC_VOICE != "offline" and time.time() - _online_failed_at > 60:
        try:
            return _online_arabic(text)
        except Exception as e:
            _online_failed_at = time.time()
            print(f"Online Arabic voice unavailable ({e!r}); using the offline one.")
    return _piper(text, "ar")


def _amplitude_envelope(audio: np.ndarray, sample_rate: int, window_ms: float = 50.0):
    window = max(1, int(sample_rate * window_ms / 1000))
    n_windows = max(1, len(audio) // window)
    levels = []
    for i in range(n_windows):
        chunk = audio[i * window:(i + 1) * window]
        levels.append(float(np.sqrt(np.mean(np.square(chunk)) + 1e-12)))
    peak = max(levels) or 1.0
    return [min(1.0, lvl / peak) for lvl in levels], window_ms / 1000.0


def _play(audio: np.ndarray, sample_rate: int, on_amplitude=None) -> None:
    sd.play(audio, samplerate=sample_rate)
    if on_amplitude:
        levels, step_seconds = _amplitude_envelope(audio, sample_rate)
        start = time.time()
        for i, level in enumerate(levels):
            on_amplitude(level)
            sleep_for = (i + 1) * step_seconds - (time.time() - start)
            if sleep_for > 0:
                time.sleep(sleep_for)
        on_amplitude(0.0)
    sd.wait()


def speak(text: str, on_amplitude=None) -> None:
    """Say text out loud (English and/or Arabic), optionally calling on_amplitude(level)
    roughly in step with playback so a UI can animate along with the voice."""
    text = clean_for_speech(text)
    if ARABIC_VOICE == "off":
        # English-only voice: Arabic text is shown on the HUD instead of being read out.
        text = re.sub(f"[{_ARABIC}][{_ARABIC}\s]*", " the Arabic text ", text)
        text = re.sub(r"\s{2,}", " ", text).strip()
    if not text:
        return
    # Synthesize everything first so there's no gap between languages mid-sentence.
    clips = []
    for lang, chunk in split_by_language(text):
        clip = _arabic(chunk) if lang == "ar" else _piper(chunk, "en")
        if clip is not None:
            clips.append(clip)
    for audio, sample_rate in clips:
        _play(audio, sample_rate, on_amplitude)
