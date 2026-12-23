import re

DESTRUCTIVE_SHELL_PATTERNS = [
    r"\bdel\b",
    r"\brm\b",
    r"\bRemove-Item\b",
    r"\berase\b",
    r"\bformat\b",
    r"\bdiskpart\b",
    r"\bshutdown\b",
    r"\brestart-computer\b",
    r"\btaskkill\b",
    r"\bstop-process\b",
    r"--force\b",
    r"-Force\b",
    r"\bgit\s+push\s+--force\b",
    r"\bgit\s+reset\s+--hard\b",
    r"\bgit\s+clean\b",
    r"\bdrop\s+table\b",
    r"\btruncate\b",
]

# Who answers "are you sure?" questions. None means ask in the terminal (main.py).
# nancy.py installs a handler that asks out loud and listens for yes/no, since
# there's no terminal to type into when she runs in the background.
_confirm_handler = None


def set_confirm_handler(handler) -> None:
    """handler(question: str, detail: str | None) -> bool"""
    global _confirm_handler
    _confirm_handler = handler


def is_destructive_shell(command: str) -> bool:
    return any(re.search(p, command, re.IGNORECASE) for p in DESTRUCTIVE_SHELL_PATTERNS)


def confirm(question: str, detail: str | None = None) -> bool:
    """Ask the user to approve an action. `question` should read naturally when spoken
    aloud; `detail` (a full path, number or command) is shown but not spoken."""
    if _confirm_handler is not None:
        return _confirm_handler(question, detail)

    print(f"\n[CONFIRMATION NEEDED] {question}")
    if detail:
        print(f"  {detail}")
    try:
        answer = input("Proceed? [y/N]: ").strip().lower()
    except (EOFError, RuntimeError):
        return False  # no terminal to ask in -> treat as "no"
    return answer == "y"
