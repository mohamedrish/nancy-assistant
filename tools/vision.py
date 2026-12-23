"""Nancy's eyes: take a photo with the webcam, understand it with a local vision model,
and draw it.

- look(question): photo + answer ("what ingredients are these?", "what is this?").
- ask_about_last_photo(question): follow-up questions about the same photo, no new photo.
- sketch(style): turn the last photo into a pencil sketch or cartoon (instant, OpenCV).
- ai_drawing(style): a new illustration of what was in the photo, drawn by SD-Turbo
  (Stable Diffusion) running on the CPU, so it doesn't fight Nancy's models for the GPU.

Photos and drawings are saved in Pictures/Nancy and opened in the default image viewer."""

import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path

from config import CAMERA_INDEX, VISION_MODEL, VISION_ON_CPU
from core import display
from core.user_folders import user_folders

_last_photo: Path | None = None
_last_caption = ""
_sd_pipe = None
_sd_lock = threading.Lock()


def _out_dir() -> Path:
    d = Path(user_folders()["Pictures"]) / "Nancy"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def take_photo() -> Path:
    """Take one webcam photo (after letting the camera adjust its exposure)."""
    global _last_photo
    import cv2

    cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap = cv2.VideoCapture(CAMERA_INDEX)
    if not cap.isOpened():
        raise RuntimeError("couldn't open the webcam (is another app using it?)")
    try:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        frame, deadline = None, time.time() + 2.5  # ~2 s for auto-exposure and focus to settle
        while time.time() < deadline:
            ok, f = cap.read()
            if ok:
                frame = f
        if frame is None:
            raise RuntimeError("the webcam didn't return a picture")
    finally:
        cap.release()
    path = _out_dir() / f"photo_{_stamp()}.jpg"
    cv2.imwrite(str(path), frame)
    _last_photo = path
    return path


def _ask_vision(path: Path, question: str) -> str:
    import ollama

    prompt = (question.strip() or "What is this?") + (
        "\nAnswer briefly and plainly (a few short sentences or a short list), based only on "
        "what is visible in the photo. If you can't tell, say so.")
    r = ollama.chat(model=VISION_MODEL, keep_alive="10m", options={"num_gpu": 0} if VISION_ON_CPU else None,
                    messages=[{"role": "user", "content": prompt, "images": [path.read_bytes()]}])
    return (r["message"]["content"] or "").strip()


def look(question: str = "What is this?") -> str:
    """Take a webcam photo now and answer a question about it."""
    display.status("Hold it up to the camera.", speak=True)
    try:
        path = take_photo()
    except Exception as e:
        return f"Couldn't take a photo: {e}"
    display.show_image(str(path))
    display.status("Looking...")
    try:
        answer = _ask_vision(path, question)
    except Exception as e:
        return f"Took the photo but couldn't look at it: {e}"
    display.show(answer)
    return answer


def ask_about_last_photo(question: str) -> str:
    """Another question about the photo already taken (no new photo)."""
    if _last_photo is None or not _last_photo.exists():
        return look(question)
    try:
        answer = _ask_vision(_last_photo, question)
    except Exception as e:
        return f"Couldn't look at the photo: {e}"
    display.show(answer)
    return answer


def _need_photo() -> Path | None:
    if _last_photo is not None and _last_photo.exists():
        return _last_photo
    try:
        return take_photo()
    except Exception:
        return None


def _open(path: Path):
    display.show_image(str(path))
    try:
        os.startfile(str(path))
    except Exception:
        pass


def sketch(style: str = "pencil") -> str:
    """Draw the last photo as a 'pencil' sketch, 'color' pencil drawing or 'cartoon'."""
    import cv2

    photo = _need_photo()
    if photo is None:
        return "Couldn't take a photo to draw."
    img = cv2.imread(str(photo))
    style = (style or "pencil").lower()
    if "cartoon" in style:
        color = cv2.bilateralFilter(img, 9, 200, 200)
        for _ in range(2):
            color = cv2.bilateralFilter(color, 9, 120, 120)
        gray = cv2.medianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), 7)
        edges = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 9, 5)
        out = cv2.bitwise_and(color, color, mask=edges)
        name = "cartoon"
    else:
        gray_sketch, color_sketch = cv2.pencilSketch(img, sigma_s=60, sigma_r=0.07, shade_factor=0.05)
        out = color_sketch if "colo" in style else gray_sketch
        name = "color_sketch" if "colo" in style else "sketch"
    path = _out_dir() / f"{name}_{_stamp()}.png"
    cv2.imwrite(str(path), out)
    _open(path)
    return f"Here's the {name.replace('_', ' ')}. It's saved in Pictures, Nancy folder."


def _sd():
    """SD-Turbo image-to-image pipeline on the CPU (loaded once, ~20 s)."""
    global _sd_pipe
    with _sd_lock:
        if _sd_pipe is None:
            import torch
            from diffusers import AutoPipelineForImage2Image

            torch.set_num_threads(max(4, (os.cpu_count() or 8) - 2))
            pipe = AutoPipelineForImage2Image.from_pretrained(
                "stabilityai/sd-turbo", variant="fp16", torch_dtype=torch.float32)
            pipe.set_progress_bar_config(disable=True)
            _sd_pipe = pipe.to("cpu")
    return _sd_pipe


def ai_drawing(style: str = "colorful illustration") -> str:
    """A new AI drawing of what's in the last photo, in the given style (e.g. 'watercolor',
    'cartoon', 'pencil drawing', 'anime', 'oil painting')."""
    global _last_caption
    photo = _need_photo()
    if photo is None:
        return "Couldn't take a photo to draw."
    try:
        subject = _ask_vision(photo, "Describe the main subject of this photo in under 15 words. "
                                     "No people's names.").split("\n")[0].strip(" .")
        subject = re.sub(r"^(the )?(main )?subject( of (this|the) (photo|image))? (is|are) ", "", subject, flags=re.I)
        subject = subject[:1].lower() + subject[1:]
    except Exception:
        subject = "the scene in the photo"
    _last_caption = subject
    display.status("Drawing... this takes up to a minute.", speak=True)
    try:
        from PIL import Image

        pipe = _sd()
        init = Image.open(photo).convert("RGB")
        init.thumbnail((512, 512))
        w, h = (init.width // 8) * 8, (init.height // 8) * 8
        init = init.resize((w, h))
        prompt = f"{style or 'colorful illustration'} of {subject}, hand-drawn, clean lines, detailed"
        image = pipe(prompt=prompt, image=init, num_inference_steps=4, strength=0.6,
                     guidance_scale=0.0).images[0]
    except Exception as e:
        return f"Couldn't make the AI drawing: {e}"
    path = _out_dir() / f"drawing_{_stamp()}.png"
    image.save(path)
    _open(path)
    return f"I drew {subject} as a {style}. It's saved in Pictures, Nancy folder."


def preload_drawing_model() -> None:
    """Load SD-Turbo in the background so the first drawing isn't slow."""
    threading.Thread(target=lambda: _safe(_sd), daemon=True).start()


def _safe(fn):
    try:
        fn()
    except Exception as e:
        print(f"[vision] couldn't preload the drawing model: {e}")
