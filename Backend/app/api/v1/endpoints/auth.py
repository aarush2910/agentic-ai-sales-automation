"""Account and session endpoints."""
import os
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

from app.api.dependencies import DatabaseDep
from app.core.refresh_tokens import SESSION_LIFETIME
from app.schemas.auth import LoginRequest, OrganizationCreate, RegisterRequest, TokenResponse
from app.services.auth_service import (
    AuthService, InvalidCredentials, RegistrationConflict, RegistrationResult,
)
from app.services.session_service import SessionService
from app.services.email_verification import EmailVerificationService


class AuthRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def safe_handler(request: Request) -> Response:
            try:
                response = await handler(request)
            except RequestValidationError as exc:
                # Keep raw passwords, tokens and malformed JSON out of error responses.
                fields = {"user", "organization", "full_name", "email", "name",
                          "password", "slug", "token"}
                invalid = sorted({str(part) for error in exc.errors()
                                  for part in error["loc"] if part in fields})
                detail = "Invalid request"
                if invalid:
                    detail += " (" + ", ".join(invalid) + ")"
                raise HTTPException(422, detail) from None
            response.headers["Cache-Control"] = "no-store"
            return response

        return safe_handler


router = APIRouter(prefix="/auth", tags=["Authentication"], route_class=AuthRoute)


class SignupBody(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    user: RegisterRequest
    organization: OrganizationCreate


class VerificationBody(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    token: SecretStr = Field(min_length=1, max_length=256, repr=False, exclude=True)


@router.post("/register", status_code=201, response_model=RegistrationResult)
async def register(body: SignupBody, db: DatabaseDep):
    try:
        service = AuthService.with_smtp(db)
    except ValidationError:
        raise HTTPException(503, "Registration mail service unavailable") from None
    try:
        return await service.register(body.user, body.organization)
    except RegistrationConflict:
        raise HTTPException(409, "Registration could not be completed") from None


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, response: Response, db: DatabaseDep):
    try:
        result = await AuthService(db).login(body)
    except InvalidCredentials:
        raise HTTPException(401, "Invalid email or password") from None
    _set_cookie(response, result.refresh_token, int(SESSION_LIFETIME.total_seconds()))
    return result.tokens


def _set_cookie(response: Response, token: SecretStr, seconds: int) -> None:
    response.set_cookie(
        key="sales_refresh",
        value=token.get_secret_value(),
        max_age=seconds,
        path="/api/v1/auth",
        httponly=True,
        secure=True,
        samesite="strict",
    )


@router.post("/verify-email")
async def verify_email(body: VerificationBody, db: DatabaseDep) -> dict[str, bool]:
    if not await EmailVerificationService(db).confirm(body.token):
        raise HTTPException(400, "Invalid or expired verification link")
    return {"verified": True}


def _cookie_token(request: Request) -> SecretStr:
    # Same-origin Swagger by default. Configure an exact trusted origin for deployment.
    expected = os.environ.get("SALES_AUTH_ORIGIN", "http://127.0.0.1:8000")
    origins = request.headers.getlist("origin")
    if not expected or expected in ("*", "null") or origins != [expected]:
        raise HTTPException(403, "Untrusted request origin")
    raw = request.cookies.get("sales_refresh")
    if not raw:
        raise HTTPException(401, "Session unavailable")
    return SecretStr(raw)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(request: Request, response: Response, db: DatabaseDep):
    token = _cookie_token(request)
    renewed = await SessionService(db).refresh(token)
    if renewed is None:
        # A concurrent successful request may already have set a newer cookie.
        raise HTTPException(401, "Session unavailable")
    access, replacement, remaining = renewed
    _set_cookie(response, replacement, remaining)
    return access


@router.post("/logout", status_code=204, response_class=Response)
async def logout(request: Request, db: DatabaseDep) -> Response:
    token = _cookie_token(request)
    if not await SessionService(db).logout(token):
        raise HTTPException(401, "Session unavailable")
    response = Response(status_code=204)
    response.delete_cookie("sales_refresh", path="/api/v1/auth", secure=True,
                           httponly=True, samesite="strict")
    return response
