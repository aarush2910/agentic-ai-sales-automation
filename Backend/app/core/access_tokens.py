"""Short-lived access tokens. Check live session and membership separately."""
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

import jwt
from bson import ObjectId

from app.models.session import SessionModel
from app.schemas.auth import TokenResponse

ISSUER = "sales-agent-auth"
AUDIENCE = "sales-agent-api"
TTL_SECONDS = 900
_REQUIRED = ["iss", "aud", "sub", "sid", "jti", "iat", "exp", "token_use"]


class InvalidAccessToken(ValueError):
    """Map to a generic 401 in the authentication dependency."""


@dataclass(frozen=True)
class AccessIdentity:
    user_id: ObjectId
    session_id: ObjectId


def _key() -> bytes:
    value = os.environ.get("SALES_JWT_KEY", "")
    if len(value) != 64 or any(c not in "0123456789abcdefABCDEF" for c in value):
        raise RuntimeError("Set SALES_JWT_KEY to 32 random bytes encoded as hex")
    return bytes.fromhex(value)


def create_access_token(session: SessionModel) -> TokenResponse:
    now = datetime.now(UTC)
    issued = int(now.timestamp())
    expires = min(issued + TTL_SECONDS, int(session.expires_at.timestamp()))
    if not session.is_valid_at(now) or expires <= issued:
        raise ValueError("Inactive session")
    payload = {
        "iss": ISSUER, "aud": AUDIENCE, "token_use": "access",
        "sub": str(session.user_id), "sid": str(session.id),
        "jti": uuid4().hex, "iat": issued, "exp": expires,
    }
    token = jwt.encode(payload, _key(), algorithm="HS256")
    return TokenResponse(access_token=token, expires_in=expires - issued)


def verify_access_token(token: str) -> AccessIdentity:
    """Verify signature and claims before reading IDs. Never log the token."""
    key = _key()
    try:
        data = jwt.decode(
            token, key, algorithms=["HS256"], issuer=ISSUER, audience=AUDIENCE,
            options={"require": _REQUIRED, "strict_aud": True},
        )
        if (
            data["token_use"] != "access"
            or type(data["iat"]) is not int
            or type(data["exp"]) is not int
            or not 0 < data["exp"] - data["iat"] <= TTL_SECONDS
            or not data["jti"]
            or not ObjectId.is_valid(data["sub"])
            or not ObjectId.is_valid(data["sid"])
        ):
            raise InvalidAccessToken
        return AccessIdentity(ObjectId(data["sub"]), ObjectId(data["sid"]))
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError):
        raise InvalidAccessToken("Invalid or expired access token") from None
