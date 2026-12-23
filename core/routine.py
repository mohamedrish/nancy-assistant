"""Learn the user's routine: remember what they ask Nancy to do and when, spot habits
(the same thing on several different days at about the same time), and offer them at the
right time: "You usually open Outlook around this time. Want me to?". Nothing is ever done
without the user saying yes.

Everything stays on this laptop in state/routine.jsonl (and state/routine_settings.json)."""

import json
import re
import statistics
import threading
from datetime import datetime, timedelta
from pathlib import Path

_DIR = Path(__file__).parent.parent / "state"
_LOG = _DIR / "routine.jsonl"
_SETTINGS = _DIR / "routine_settings.json"
_lock = threading.Lock()

MIN_DAYS = 3          # a habit = done on at least this many different days...
WINDOW_MIN = 45       # ...within this many minutes of its usual time
LOOKBACK_DAYS = 30

# Not learned: sending messages, replies and calls (each one is different and personal),
# and one-off reads of specific items.
_SKIP = re.compile(r"\b(with the text|reply|send|call|text message|whatsapp message to|delete|"
                   r"email number|chat number|conversation number|link|"
                   r"pause|resume|next|previous|skip|volume|louder|quieter|mute|shuffle|repeat|"
                   r"close|minimi[sz]e|maximi[sz]e)\b", re.I)
_SKIP_AGENTS = {"vision_agent", "system_agent"}  # webcam looks and file changes are one-offs


def _key(agent: str, instruction: str) -> str:
    text = re.sub(r"[^\w\s']", "", instruction.lower()).strip()
    text = re.sub(r"\s+", " ", text)
    return f"{agent}|{text}"


def record(agent: str, instruction: str) -> None:
    """Remember one thing the user had Nancy do."""
    if not instruction.strip() or agent in _SKIP_AGENTS or _SKIP.search(instruction):
        return
    entry = {"at": datetime.now().isoformat(timespec="minutes"), "agent": agent,
             "instruction": instruction.strip(), "key": _key(agent, instruction)}
    with _lock:
        _DIR.mkdir(exist_ok=True)
        with _LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _entries():
    if not _LOG.exists():
        return []
    cutoff = datetime.now() - timedelta(days=LOOKBACK_DAYS)
    out = []
    for line in _LOG.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
            e["dt"] = datetime.fromisoformat(e["at"])
            if e["dt"] >= cutoff:
                out.append(e)
        except Exception:
            pass
    return out


def _settings() -> dict:
    try:
        return json.loads(_SETTINGS.read_text(encoding="utf-8"))
    except Exception:
        return {"blocked": [], "offered": {}}


def _save_settings(s: dict) -> None:
    _DIR.mkdir(exist_ok=True)
    _SETTINGS.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")


def habits() -> list[dict]:
    """Things done on MIN_DAYS+ different days at a consistent time of day."""
    by_key: dict[str, list] = {}
    for e in _entries():
        by_key.setdefault(e["key"], []).append(e)
    blocked = set(_settings()["blocked"])
    found = []
    for key, items in by_key.items():
        if key in blocked:
            continue
        # one sample per day (the first time that day)
        per_day = {}
        for e in sorted(items, key=lambda e: e["dt"]):
            per_day.setdefault(e["dt"].date(), e)
        if len(per_day) < MIN_DAYS:
            continue
        minutes = [e["dt"].hour * 60 + e["dt"].minute for e in per_day.values()]
        usual = int(statistics.median(minutes))
        close = [m for m in minutes if abs(m - usual) <= WINDOW_MIN]
        if len(close) < MIN_DAYS:
            continue
        weekdays = {e["dt"].weekday() for e in per_day.values() if abs(e["dt"].hour * 60 + e["dt"].minute - usual) <= WINDOW_MIN}
        latest = max(items, key=lambda e: e["dt"])
        found.append({"key": key, "agent": latest["agent"], "instruction": latest["instruction"],
                      "minute": usual, "days": len(close), "weekdays_only": weekdays <= {0, 1, 2, 3, 4} and len(weekdays) >= 3,
                      "weekends_only": weekdays <= {5, 6}})
    return sorted(found, key=lambda h: h["minute"])


def _clock(minute: int) -> str:
    return datetime(2000, 1, 1, minute // 60, minute % 60).strftime("%I:%M %p").lstrip("0")


def describe() -> str:
    hs = habits()
    if not hs:
        n = len(_entries())
        return ("I haven't spotted any habits yet. I learn them once you ask for the same thing "
                f"on {MIN_DAYS} different days at about the same time." + (f" ({n} requests remembered so far.)" if n else ""))
    lines = []
    for i, h in enumerate(hs, 1):
        when = " on weekdays" if h["weekdays_only"] else " on weekends" if h["weekends_only"] else ""
        lines.append(f"{i}. Around {_clock(h['minute'])}{when}: {h['instruction'].rstrip('.')} ({h['days']} days)")
    return "Your routine:\n" + "\n".join(lines)


def suggestion_now(now: datetime | None = None):
    """A habit that's due now and hasn't been done or offered today, else None."""
    now = now or datetime.now()
    minute = now.hour * 60 + now.minute
    s = _settings()
    today = now.date().isoformat()
    done_today = {e["key"] for e in _entries() if e["dt"].date() == now.date()}
    for h in habits():
        if abs(h["minute"] - minute) > WINDOW_MIN:
            continue
        if h["weekdays_only"] and now.weekday() > 4 or h["weekends_only"] and now.weekday() < 5:
            continue
        if h["key"] in done_today or s["offered"].get(h["key"]) == today:
            continue
        return h
    return None


def mark_offered(habit: dict) -> None:
    s = _settings()
    s["offered"][habit["key"]] = datetime.now().date().isoformat()
    _save_settings(s)


def stop_suggesting(which: str) -> str:
    """Never suggest a habit again: its number from describe(), or words from it."""
    hs = habits()
    if not hs:
        return "There are no habits to stop."
    which = which.strip().lower()
    pick = None
    if which.isdigit() and 0 < int(which) <= len(hs):
        pick = hs[int(which) - 1]
    else:
        pick = next((h for h in hs if which and which in h["instruction"].lower()), None)
    if pick is None:
        return f"No habit matches '{which}'."
    s = _settings()
    s["blocked"].append(pick["key"])
    _save_settings(s)
    return f"Okay, I won't suggest '{pick['instruction'].rstrip('.')}' again."


def forget_all() -> str:
    """Erase everything learned about the routine."""
    with _lock:
        for p in (_LOG, _SETTINGS):
            if p.exists():
                p.unlink()
    return "I've forgotten your routine. I'll start learning again from now."
