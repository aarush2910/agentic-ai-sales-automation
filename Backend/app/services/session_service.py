"""Renew only active, verified accounts. Never extend the session deadline."""
from pydantic import SecretStr
from pymongo.asynchronous.database import AsyncDatabase

from app.core.access_tokens import create_access_token
from app.models.auth_base import utc_now
from app.repositories.session_repository import SessionRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import TokenResponse


class SessionService:
    def __init__(self, db: AsyncDatabase):
        self.sessions = SessionRepository(db)
        self.users = UserRepository(db)

    async def refresh(self, token: SecretStr) -> tuple[TokenResponse, SecretStr, int] | None:
        rotated = await self.sessions.rotate(token)
        if rotated is None:
            return None
        session, replacement = rotated
        user = await self.users.get_active_by_id(session.user_id)
        if user is None or not user.is_verified:
            await self.sessions.revoke(session.id, session.user_id)
            return None
        try:
            access = create_access_token(session)
        except ValueError:
            return None
        remaining = int((session.expires_at - utc_now()).total_seconds())
        if remaining < 1:
            return None
        return access, replacement, remaining

    async def logout(self, token: SecretStr) -> bool:
        return await self.sessions.revoke_by_refresh(token)
