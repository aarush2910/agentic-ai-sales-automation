"""Opaque refresh credentials. Never log cookie values or session documents."""
import re
import secrets
from datetime import timedelta
from hashlib import sha256

from bson import ObjectId
from pydantic import SecretStr

from app.models.auth_base import utc_now
from app.models.session import SessionModel

SESSION_LIFETIME = timedelta(days=7)
_FORMAT = re.compile(r"([0-9a-f]{24})\.[0-9a-f]{64}")


def issue_refresh_token(session_id: ObjectId) -> SecretStr:
    """The public session ID enables indexed lookup. The random part is secret."""
    return SecretStr(f"{session_id}.{secrets.token_hex(32)}")


def refresh_session_id(token: SecretStr) -> ObjectId | None:
    """Return an untrusted lookup ID only. This does not authenticate a user."""
    match = _FORMAT.fullmatch(token.get_secret_value())
    return ObjectId(match.group(1)) if match else None


def hash_refresh_token(token: SecretStr) -> SecretStr:
    """Hash the entire high-entropy credential, including its session ID."""
    if refresh_session_id(token) is None:
        raise ValueError("Invalid refresh token")
    return SecretStr(sha256(token.get_secret_value().encode("ascii")).hexdigest())


def create_refresh_session(user_id: ObjectId) -> tuple[SessionModel, SecretStr]:
    """Persist session.to_document() before setting the cookie."""
    now = utc_now()
    session_id = ObjectId()
    token = issue_refresh_token(session_id)
    session = SessionModel(
        id=session_id, user_id=user_id, refresh_token_hash=hash_refresh_token(token),
        created_at=now, expires_at=now + SESSION_LIFETIME,
    )
    return session, token


def verify_refresh_token(token: SecretStr, session: SessionModel) -> bool:
    """Validate a loaded session. Rotation must also atomically match the old hash."""
    if refresh_session_id(token) != session.id or not session.is_valid_at(utc_now()):
        return False
    return secrets.compare_digest(
        hash_refresh_token(token).get_secret_value().encode("ascii"),
        session.refresh_token_hash.get_secret_value().encode("utf-8"),
    )
