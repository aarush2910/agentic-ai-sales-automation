"""Transactional verification mail only. Never log the message or SMTP credentials."""
import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import Literal
from urllib.parse import urlencode

from anyio import CapacityLimiter, to_thread
from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl, SecretStr, field_validator
from pymongo.asynchronous.database import AsyncDatabase

from app.services.email_verification import EmailVerificationService, LIFETIME

_jobs = CapacityLimiter(4)


class DeliveryError(Exception):
    """Provider failure with no recipient, token or server response in the message."""


class SMTPSettings(BaseModel):
    model_config = ConfigDict(frozen=True, hide_input_in_errors=True, extra="forbid")
    host: str = Field(min_length=1, pattern=r"^[A-Za-z0-9.-]+$")
    port: int = Field(ge=1, le=65535)
    mode: Literal["starttls", "ssl"]
    username: str = Field(min_length=1, repr=False)
    password: SecretStr = Field(min_length=1, exclude=True, repr=False)
    sender: EmailStr
    frontend_origin: HttpUrl

    @field_validator("frontend_origin")
    @classmethod
    def validate_origin(cls, url: HttpUrl) -> HttpUrl:
        if (url.username is not None or url.password is not None or url.query is not None
                or url.fragment is not None or url.path != "/"):
            raise ValueError("Supply a frontend origin without path or credentials")
        if url.scheme != "https" and url.host not in ("localhost", "127.0.0.1", "[::1]"):
            raise ValueError("Use HTTPS outside local development")
        return url

    @classmethod
    def from_env(cls) -> "SMTPSettings":
        return cls.model_validate({
            field: os.environ.get("SALES_SMTP_" + field.upper()) for field in cls.model_fields
        })


class SMTPVerificationMailer:
    def __init__(self, settings: SMTPSettings):
        self.settings = settings

    async def deliver(self, recipient: str, token: SecretStr) -> None:
        await to_thread.run_sync(self._send, recipient, token, limiter=_jobs)

    def _send(self, recipient: str, token: SecretStr) -> None:
        cfg = self.settings
        fragment = urlencode({"token": token.get_secret_value()})
        link = f"{cfg.frontend_origin}verify-email#{fragment}"
        message = EmailMessage()
        message["From"] = cfg.sender
        message["To"] = recipient
        message["Subject"] = "Verify your Sales Agent email"
        message["Date"] = formatdate(localtime=False)
        message["Message-ID"] = make_msgid(domain=cfg.sender.rsplit("@", 1)[1])
        minutes = int(LIFETIME.total_seconds() // 60)
        message.set_content(
            f"Open this link and confirm your email within {minutes} minutes.\n\n"
            f"{link}\n\nIf you did not request this, ignore this email.\n",
            cte="quoted-printable",
        )
        self._transmit(message, recipient)

    def send_self_test(self) -> None:
        """Synchronous CLI diagnostic. Only the authenticated sender receives mail."""
        cfg = self.settings
        if cfg.username != cfg.sender:
            raise ValueError("Self-test requires matching sender and login")
        message = EmailMessage()
        message["From"] = message["To"] = cfg.sender
        message["Subject"] = "Sales Agent | SMTP self-test"
        message["Date"] = formatdate(localtime=False)
        message["Message-ID"] = make_msgid(domain=cfg.sender.rsplit("@", 1)[1])
        message.set_content("Your Sales Agent SMTP test reached this mailbox. No action required.")
        self._transmit(message, cfg.sender)

    def _transmit(self, message: EmailMessage, recipient: str) -> None:
        cfg = self.settings
        context = ssl.create_default_context()
        try:
            if cfg.mode == "ssl":
                connection = smtplib.SMTP_SSL(cfg.host, cfg.port, timeout=15, context=context)
            else:
                connection = smtplib.SMTP(cfg.host, cfg.port, timeout=15)
            with connection as smtp:
                if cfg.mode == "starttls":
                    smtp.starttls(context=context)
                smtp.login(cfg.username, cfg.password.get_secret_value())
                refused = smtp.send_message(message, from_addr=cfg.sender, to_addrs=[recipient])
                if refused:
                    raise DeliveryError("Verification email rejected")
        except (OSError, UnicodeError):
            raise DeliveryError("Verification email delivery failed") from None


async def send_verification_email(db: AsyncDatabase, email: str, settings: SMTPSettings) -> None:
    """Call only after registration commits, or through a rate-limited resend handler."""
    mailer = SMTPVerificationMailer(settings)
    await EmailVerificationService(db).request_verification(email, mailer.deliver)
