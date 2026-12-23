"""A small local address book (contacts.json) so Nancy can turn "Mom" into a number.
WhatsApp links and Phone Link calls both need real numbers in international format."""

import difflib
import json
import re
from pathlib import Path

from core.guardrails import confirm

CONTACTS_FILE = Path(__file__).parent.parent / "contacts.json"


def _load() -> dict:
    if CONTACTS_FILE.exists():
        return json.loads(CONTACTS_FILE.read_text(encoding="utf-8"))
    return {}


def _save(contacts: dict) -> None:
    CONTACTS_FILE.write_text(json.dumps(contacts, indent=2, ensure_ascii=False), encoding="utf-8")


def normalize_number(number: str) -> str | None:
    """Return '+<digits>' or None. Requires a country code (leading + or 00)."""
    raw = number.strip()
    digits = re.sub(r"\D", "", raw)
    if raw.startswith("00"):
        digits = digits[2:]
    elif not raw.startswith("+"):
        return None
    return f"+{digits}" if 8 <= len(digits) <= 15 else None


def resolve(name_or_number: str) -> tuple[str, str] | None:
    """('Mom', '+201001234567') for a saved name (close spellings allowed) or a
    number with a country code; None if neither."""
    number = normalize_number(name_or_number)
    if number:
        return number, number

    contacts = _load()
    by_lower = {k.lower(): k for k in contacts}
    key = name_or_number.strip().lower()
    if key not in by_lower:
        close = difflib.get_close_matches(key, by_lower, n=1, cutoff=0.75)
        if not close:
            return None
        key = close[0]
    name = by_lower[key]
    return name, contacts[name]


def lookup_contact(name: str) -> str:
    found = resolve(name)
    if not found:
        return f"No saved contact matches '{name}'. Ask the user for the number including the country code."
    return f"{found[0]}: {found[1]}"


def list_contacts() -> str:
    contacts = _load()
    if not contacts:
        return "No contacts saved yet."
    return "\n".join(f"{name}: {number}" for name, number in sorted(contacts.items()))


def add_contact(name: str, number: str) -> str:
    normalized = normalize_number(number)
    if not normalized:
        return (f"'{number}' isn't a full international number. Ask the user for it with the "
                f"country code, e.g. +20 100 123 4567.")
    contacts = _load()
    existing = next((k for k in contacts if k.lower() == name.strip().lower()), None)
    if existing and contacts[existing] != normalized:
        if not confirm(f"Replace {existing}'s number?", detail=f"{contacts[existing]} -> {normalized}"):
            return "denied_by_user"
        del contacts[existing]
    contacts[name.strip()] = normalized
    _save(contacts)
    return f"Saved {name.strip()}: {normalized}"
