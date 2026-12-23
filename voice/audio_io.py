import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16000
FRAME_SECONDS = 0.1

_noise_floor = None


def record_seconds(duration: float) -> np.ndarray:
    audio = sd.rec(int(duration * SAMPLE_RATE), samplerate=SAMPLE_RATE, channels=1, dtype="float32")
    sd.wait()
    return audio.flatten()


def rms(audio: np.ndarray) -> float:
    if audio.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(audio)) + 1e-12))


def peak_frame_rms(audio: np.ndarray) -> float:
    """Loudest 100ms frame. Averaging over a whole clip dilutes a short word like
    "Nancy" into the surrounding silence, so speech detection looks at frames instead."""
    frame = int(SAMPLE_RATE * FRAME_SECONDS)
    n = len(audio) // frame
    if n == 0:
        return rms(audio)
    frames = audio[: n * frame].reshape(n, frame)
    return float(np.sqrt(np.mean(np.square(frames), axis=1)).max())


def noise_floor() -> float:
    """Room-noise level, measured once from 1.5s of audio (20th-percentile frame,
    so a stray noise or the user talking during calibration doesn't inflate it)."""
    global _noise_floor
    if _noise_floor is None:
        audio = record_seconds(1.5)
        frame = int(SAMPLE_RATE * FRAME_SECONDS)
        n = len(audio) // frame
        frames = audio[: n * frame].reshape(n, frame)
        _noise_floor = float(np.percentile(np.sqrt(np.mean(np.square(frames), axis=1)), 20))
    return _noise_floor


def speech_threshold() -> float:
    # This laptop's mic array applies noise suppression that outputs exact zeros during
    # silence (measured noise floor = 0), and normal speech from across the desk only
    # reaches ~0.005, so the floor here has to be low.
    return max(0.0025, noise_floor() * 3.0)


def normalize(audio: np.ndarray, target_peak: float = 0.9, max_gain: float = 40.0) -> np.ndarray:
    """Boost quiet recordings before transcription. Gain is capped so near-silence
    isn't amplified into loud noise."""
    peak = float(np.abs(audio).max()) if audio.size else 0.0
    if peak <= 0.0:
        return audio
    gain = min(max_gain, target_peak / peak)
    return (audio * gain).astype("float32")


def record_until_silence(
    max_duration: float = 12.0,
    silence_duration: float = 1.2,
    min_speech_duration: float = 0.3,
    no_speech_timeout: float = 5.0,
    on_level=None,
) -> np.ndarray:
    """Record until the user stops talking. Gives up early (returns what it has) if
    nobody starts talking within no_speech_timeout seconds. on_level(0..1) is called
    every 100ms with the mic level, for the HUD."""
    threshold = speech_threshold()
    chunk_size = int(SAMPLE_RATE * FRAME_SECONDS)
    step = chunk_size / SAMPLE_RATE
    chunks = []
    silence_run = 0.0
    speech_seen = 0.0
    elapsed = 0.0

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32") as stream:
        while elapsed < max_duration:
            data, _ = stream.read(chunk_size)
            data = data.flatten()
            chunks.append(data)
            elapsed += step

            level = rms(data)
            if on_level:
                # 0..1 for the HUD; normal speech on this mic is only ~2-4x the threshold.
                on_level(min(1.0, level / (threshold * 5)))

            if level >= threshold:
                speech_seen += step
                silence_run = 0.0
            else:
                silence_run += step

            if speech_seen >= min_speech_duration and silence_run >= silence_duration:
                break
            if speech_seen == 0.0 and elapsed >= no_speech_timeout:
                break

    return np.concatenate(chunks) if chunks else np.array([], dtype="float32")
