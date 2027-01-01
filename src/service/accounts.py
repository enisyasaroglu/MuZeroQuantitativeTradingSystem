"""
Accounts: passwords and session tokens for signing in to the app.

Reading is open to anyone who can reach the server; changes need either a
signed-in account or the server's API token (TRADING_API_TOKEN, for scripts).
Two roles: a trader makes changes; an admin can also add and remove accounts.

Passwords are stored as scrypt hashes with a random salt. A session token is
random, shown to the browser once, and stored only as its SHA-256 hash, so a
copy of the database cannot be used to sign in. Changing a password ends the
account's other sessions.
"""

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

USERNAME = re.compile(r"^[a-z0-9][a-z0-9_.\-]{1,62}$")
ROLES = ("admin", "trader")
MIN_PASSWORD = 10
SESSION_DAYS = 30
_SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, dklen=32, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        scheme, salt, digest = stored.split("$")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    candidate = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), dklen=32, **_SCRYPT)
    return hmac.compare_digest(candidate.hex(), digest)


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def session_expiry(now: Optional[datetime] = None) -> str:
    now = now or datetime.now(timezone.utc)
    return (now + timedelta(days=SESSION_DAYS)).isoformat(timespec="seconds")


def validate(username: Optional[str] = None, password: Optional[str] = None, role: Optional[str] = None,
             tz: Optional[str] = None, display_name: Optional[str] = None):
    """Raise ValueError for the first field that is not acceptable."""
    if username is not None and not USERNAME.match(username):
        raise ValueError("Username: 2-63 characters, lower-case letters, digits, '_', '.' or '-'")
    if password is not None and len(password) < MIN_PASSWORD:
        raise ValueError(f"Password: at least {MIN_PASSWORD} characters")
    if role is not None and role not in ROLES:
        raise ValueError(f"Role: one of {', '.join(ROLES)}")
    if display_name is not None and not 1 <= len(display_name.strip()) <= 80:
        raise ValueError("Name: 1-80 characters")
    if tz is not None:
        try:
            ZoneInfo(tz)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(f"Unknown time zone {tz!r}") from None


def public(user: dict) -> dict:
    """What the API shows of an account: never the password hash."""
    return {k: user[k] for k in ("username", "display_name", "role", "timezone", "created_at")}
