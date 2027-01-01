"""Workspace registration and account login."""
from typing import Literal

from pymongo.errors import PyMongoError
from pydantic import BaseModel, Field, SecretStr
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.write_concern import WriteConcern

from app.core.access_tokens import create_access_token
from app.core.passwords import hash_password, verify_and_rehash
from app.models.membership import MembershipModel, MembershipRole
from app.models.organization import OrganizationModel
from app.models.user import UserModel
from app.repositories.membership_repository import MembershipRepository
from app.repositories.organization_repository import DuplicateSlugError, OrganizationRepository
from app.repositories.session_repository import SessionRepository
from app.repositories.user_repository import DuplicateEmailError, UserRepository
from app.schemas.auth import (
    LoginRequest, OrganizationCreate, OrganizationResponse, RegisterRequest,
    TokenResponse, UserResponse,
)


from app.services.email_verification import Delivery, EmailVerificationService
from app.services.smtp_delivery import DeliveryError, SMTPSettings, SMTPVerificationMailer


class InvalidCredentials(Exception):
    """Map to the same generic HTTP 401 for every rejected login."""

    def __init__(self) -> None:
        super().__init__("Invalid email or password")


class LoginResult(BaseModel):
    """Internal result. Return only the tokens field in the response body."""
    tokens: TokenResponse = Field(repr=False)
    refresh_token: SecretStr = Field(exclude=True, repr=False)


class RegistrationConflict(Exception):
    """Translate to a generic conflict at the HTTP boundary."""


class RegistrationResult(BaseModel):
    user: UserResponse
    organization: OrganizationResponse
    verification_email: Literal["disabled", "accepted", "unconfirmed"] = "disabled"


class AuthService:
    @classmethod
    def with_smtp(cls, db: AsyncDatabase, settings: SMTPSettings | None = None) -> "AuthService":
        """Resolve configuration before any registration writes."""
        mailer = SMTPVerificationMailer(settings or SMTPSettings.from_env())
        return cls(db, deliver=mailer.deliver)

    def __init__(self, db: AsyncDatabase, *, deliver: Delivery | None = None) -> None:
        self.deliver = deliver
        self.client = db.client
        self.users = UserRepository(db)
        self.db = db
        self.organizations = OrganizationRepository(db)
        self.memberships = MembershipRepository(db)

    async def register(
        self, request: RegisterRequest, organization: OrganizationCreate
    ) -> RegistrationResult:
        # Hash once, before opening the transaction. Retries reuse the same IDs.
        user = UserModel(
            full_name=request.full_name,
            email=request.email,
            password_hash=await hash_password(request.password),
        )
        workspace = OrganizationModel(name=organization.name, slug=organization.slug)
        owner = MembershipModel(
            user_id=user.id, organization_id=workspace.id, role=MembershipRole.OWNER
        )
        result = RegistrationResult(
            user=UserResponse.model_validate(user),
            organization=OrganizationResponse.model_validate(workspace),
        )

        async def persist(session: AsyncClientSession) -> None:
            # PyMongo may retry this callback. Keep email and other side effects out.
            await self.users.create(user, session=session)
            await self.organizations.create(workspace, session=session)
            await self.memberships.create(owner, session=session)

        try:
            async with self.client.start_session() as session:
                await session.with_transaction(
                    persist, write_concern=WriteConcern(w="majority")
                )
        except (DuplicateEmailError, DuplicateSlugError):
            raise RegistrationConflict("Registration could not be completed") from None
        # Outside the retryable transaction. Never retry the entire signup for mail.
        deliver = self.deliver
        if deliver is not None:
            result.verification_email = "unconfirmed"

            async def notify(address: str, token: SecretStr) -> None:
                await deliver(address, token)
                result.verification_email = "accepted"

            try:
                await EmailVerificationService(self.db).request_verification(user.email, notify)
            except (DeliveryError, PyMongoError):
                # The account is committed. Allow a separate resend after cooldown.
                result.verification_email = "unconfirmed"
        return result

    async def login(self, request: LoginRequest) -> LoginResult:
        user = await self.users.get_by_email(request.email)
        if user is None:
            # Spend comparable Argon2 work on unknown emails. Discard the result.
            await hash_password(request.password)
            raise InvalidCredentials()

        valid, replacement = await verify_and_rehash(request.password, user.password_hash)
        if not valid or not user.is_active or not user.is_verified:
            raise InvalidCredentials()

        if replacement is not None:
            matched = await self.users.rehash_if_current(
                user.id, user.password_hash, replacement
            )
            if not matched:
                raise InvalidCredentials()

        # Recheck account state after expensive password verification.
        current = await self.users.get_active_by_id(user.id)
        expected = replacement if replacement is not None else user.password_hash
        if current is None or not current.is_verified or current.password_hash != expected:
            raise InvalidCredentials()

        sessions = SessionRepository(self.db)
        session, refresh = await sessions.create(user.id)
        try:
            tokens = create_access_token(session)
            return LoginResult(tokens=tokens, refresh_token=refresh)
        except Exception:
            # Do not leave a usable session after a signing/configuration failure.
            await sessions.revoke(session.id, user.id)
            raise
