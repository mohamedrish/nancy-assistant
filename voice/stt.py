import os
import re
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel

from config import STT_DEVICE, STT_MODEL
from voice.audio_io import normalize, peak_frame_rms, speech_threshold

LANGUAGES = ("en", "ar")

_command_model = None


def _add_nvidia_dlls() -> None:
    """Make the pip-installed NVIDIA libraries (nvidia-cublas-cu12, nvidia-cudnn-cu12)
    findable, so the model can run on the GPU."""
    import importlib.util

    spec = importlib.util.find_spec("nvidia")
    if spec is None or not spec.submodule_search_locations:
        return
    for root in spec.submodule_search_locations:
        for bin_dir in Path(root).glob("*/bin"):
            os.environ["PATH"] = f"{bin_dir}{os.pathsep}{os.environ['PATH']}"
            try:
                os.add_dll_directory(str(bin_dir))
            except OSError:
                pass


def _load_on_gpu():
    _add_nvidia_dlls()
    model = WhisperModel(STT_MODEL, device="cuda", compute_type="int8_float16")
    # Missing GPU libraries only show up on first use, so run a tiny clip through it.
    segments, _ = model.transcribe(np.zeros(16000, dtype="float32"), language="en", beam_size=1)
    list(segments)
    return model


def _get_command_model():
    """The GPU is ~10x faster for this model; fall back to the CPU if it can't be used."""
    global _command_model
    if _command_model is None:
        if STT_DEVICE in ("auto", "cuda"):
            try:
                _command_model = _load_on_gpu()
                print(f"Speech recognition: {STT_MODEL} on GPU")
                return _command_model
            except Exception as e:
                print(f"Speech recognition can't use the GPU ({e}); using the CPU.")
        _command_model = WhisperModel(STT_MODEL, device="cpu", compute_type="int8", cpu_threads=8)
        print(f"Speech recognition: {STT_MODEL} on CPU")
    return _command_model


def _drop_repeats(text: str) -> str:
    """Whisper sometimes loops and emits the same sentence several times in a row
    ("I'm so happy. I'm so happy. I'm so happy."). Keep one copy of each run."""
    sentences = re.split(r"(?<=[.!?؟])\s+", text.strip())
    kept = []
    for s in sentences:
        if not kept or s.lower().strip(" .!?؟") != kept[-1].lower().strip(" .!?؟"):
            kept.append(s)
    return " ".join(kept)


# Things Whisper invents when it's handed silence or noise (they come from video
# subtitles in its training data).
_HALLUCINATIONS = re.compile(
    r"^\W*(thanks? (you )?for watching.*|you|bye|subtitles by.*|please subscribe.*|"
    r"ترجمة.*|اشتركوا في القناة.*|شكرا على المشاهدة.*|شكرا للمشاهدة.*)\W*$",
    re.IGNORECASE,
)


def _run(model, audio, language):
    segments, info = model.transcribe(
        audio,
        language=language,
        beam_size=5,
        # Stops one segment's text from priming the next, which causes repetition loops.
        condition_on_previous_text=False,
    )
    # Drop segments the model itself thinks are not speech.
    kept = [s.text.strip() for s in segments
            if not (s.no_speech_prob > 0.6 and s.avg_logprob < -0.8)]
    return " ".join(t for t in kept if t), info


def transcribe(audio) -> str:
    """Speech to text in English or Arabic (whichever was spoken). Returns "" for
    silence/noise instead of guessing."""
    if audio is None or len(audio) == 0 or peak_frame_rms(audio) < speech_threshold():
        return ""
    model = _get_command_model()
    audio = normalize(audio)

    text, info = _run(model, audio, None)
    if info.language not in LANGUAGES:
        # Auto-detect picked some other language; redo it as the likelier of ours.
        probs = dict(info.all_language_probs or [])
        best = max(LANGUAGES, key=lambda lang: probs.get(lang, 0.0))
        text, _ = _run(model, audio, best)

    text = _drop_repeats(text)
    return "" if _HALLUCINATIONS.match(text) else text
