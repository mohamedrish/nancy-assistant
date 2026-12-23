"""Send email through Gmail's SMTP server using a Gmail App Password from .env.

Check the settings without sending anything:
    python -m tools.email_ops
"""

import re
import smtplib
from email.mime.text import MIMEText

from config import EMAIL_ADDRESS, EMAIL_APP_PASSWORD, EMAIL_SMTP_HOST, EMAIL_SMTP_PORT
from core.guardrails import confirm

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_NOT_SET = ("Email isn't set up yet: EMAIL_ADDRESS and EMAIL_APP_PASSWORD need to be filled in "
            "the .env file (see the README), then Nancy restarted.")


def _login(server: smtplib.SMTP) -> None:
    server.starttls()
    server.login(EMAIL_ADDRESS, EMAIL_APP_PASSWORD)


def send_email(to: str, subject: str, body: str) -> str:
    if not EMAIL_ADDRESS or not EMAIL_APP_PASSWORD:
        return _NOT_SET
    to = to.strip()
    if not _EMAIL.match(to):
        return f"'{to}' isn't a valid email address. Ask the user for the full address."

    if not confirm(f"Send an email to {to} with the subject {subject}?", detail=body):
        return "denied_by_user"

    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = EMAIL_ADDRESS
    msg["To"] = to
    try:
        with smtplib.SMTP(EMAIL_SMTP_HOST, EMAIL_SMTP_PORT, timeout=30) as server:
            _login(server)
            server.sendmail(EMAIL_ADDRESS, [to], msg.as_string())
        return f"Email sent to {to}."
    except smtplib.SMTPAuthenticationError:
        return ("Gmail rejected the sign-in. The App Password in .env is probably wrong or was "
                "revoked; make a new one and update .env.")
    except Exception as e:
        return f"Error sending email: {e}"


def check_login() -> str:
    """Sign in to the mail server without sending anything."""
    if not EMAIL_ADDRESS or not EMAIL_APP_PASSWORD:
        return _NOT_SET
    try:
        with smtplib.SMTP(EMAIL_SMTP_HOST, EMAIL_SMTP_PORT, timeout=30) as server:
            _login(server)
        return f"Signed in to {EMAIL_SMTP_HOST} as {EMAIL_ADDRESS}. Email is ready."
    except smtplib.SMTPAuthenticationError:
        return "Sign-in failed: Gmail rejected the App Password. Make a new one and update .env."
    except Exception as e:
        return f"Couldn't reach the mail server: {e}"


if __name__ == "__main__":
    print(check_login())
