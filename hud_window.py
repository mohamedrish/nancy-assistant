import json
import threading
import time
from pathlib import Path

import webview

HUD_HTML = str(Path(__file__).parent / "hud" / "index.html")


def create_hud_window():
    """Create the (initially hidden) pywebview window. Call this once from the main
    thread before webview.start(); pass the result to Hud() inside the worker function
    webview.start() invokes."""
    return webview.create_window(
        "Nancy",
        HUD_HTML,
        # a little larger than the 920x540 design: Windows takes the (invisible) frame
        # out of this size, and the page scales itself to whatever is left
        width=940,
        height=584,
        frameless=True,
        easy_drag=True,
        on_top=True,
        transparent=True,
        hidden=True,
    )


class Hud:
    """Thin wrapper around an existing pywebview window, exposing the HUD's JS API."""

    def __init__(self, window):
        self.window = window
        self._visible = False
        self._make_transparent()
        threading.Thread(target=self._stats_loop, daemon=True).start()

    def _make_transparent(self):
        """pywebview's own transparency leaves a solid rectangle on this machine, so use
        the Windows way: paint the window one exact colour and tell Windows that colour
        is see-through (and click-through)."""
        try:
            from System import Action
            from System.Drawing import Color

            # the native window only exists once pywebview has finished creating it
            self.window.events.before_show.wait(15)
            deadline = time.time() + 10
            while self.window.native is None and time.time() < deadline:
                time.sleep(0.1)
            form = self.window.native
            key = Color.FromArgb(1, 2, 3)

            def apply():
                form.BackColor = key
                form.TransparencyKey = key

            form.Invoke(Action(apply))
        except Exception as e:
            print(f"Couldn't make the HUD window transparent: {e}")

    def _js(self, code: str):
        try:
            self.window.evaluate_js(code)
        except Exception:
            pass  # a HUD glitch must never break a request

    def _stats_loop(self):
        """Feed the CPU / memory / battery meters while the HUD is on screen."""
        try:
            import psutil
        except ImportError:
            return
        while True:
            time.sleep(1.5)
            if not self._visible:
                continue
            battery = psutil.sensors_battery()
            self._js("setStats(%s)" % json.dumps({
                "cpu": psutil.cpu_percent(),
                "mem": psutil.virtual_memory().percent,
                "bat": battery.percent if battery else None,
                "plugged": bool(battery and battery.power_plugged),
            }))

    def show(self):
        self._js("onShow()")
        self.window.show()
        self._visible = True

    def hide(self):
        self._visible = False
        self.window.hide()

    def set_state(self, state: str):
        self._js(f"setState({json.dumps(state)})")

    def set_amplitude(self, level: float):
        self._js(f"setAmplitude({float(level):.3f})")

    def set_caption(self, text: str):
        self._js(f"setCaption({json.dumps(text)})")

    def add_line(self, who: str, text: str):
        """Add a line to the conversation log; who is "you" or "nancy"."""
        self._js(f"addLine({json.dumps(who)}, {json.dumps(text)})")

    def add_image(self, path: str):
        """Show a photo or drawing in the conversation log (as a small thumbnail)."""
        try:
            import base64
            import io

            from PIL import Image

            img = Image.open(path).convert("RGB")
            img.thumbnail((360, 240))
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=80)
            url = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        except Exception:
            return
        self._js(f"addImage({json.dumps(url)})")

    def set_mode(self, mode: str):
        """Show "voice" or "silent" on the HUD."""
        self._js(f"setMode({json.dumps(mode)})")

    def clear_log(self):
        self._js("clearLog()")
