from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlsplit

import mongomock
import pytest
from pydantic import SecretStr, ValidationError
from pymongo.errors import ConnectionFailure, DuplicateKeyError

from app.schemas.auth import OrganizationCreate, RegisterRequest
from app.services.auth_service import AuthService, RegistrationConflict
from app.services.email_verification import EmailVerificationService
from app.services.smtp_delivery import DeliveryError, SMTPSettings

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def signup():
    db = MagicMock()
    data = mongomock.MongoClient().db
    tables = {name: AsyncMock() for name in ("users", "organizations", "memberships")}
    db.__getitem__.side_effect = tables.__getitem__
    for table in tables.values():
        table.insert_one.return_value = MagicMock(acknowledged=True)
    tables["users"].find_one.side_effect = data.users.find_one
    tables["users"].update_one.side_effect = data.users.update_one
    session = db.client.start_session.return_value
    session.__aenter__.return_value = session

    async def commit(callback, **kwargs):
        await callback(session)
        data.users.insert_one(tables["users"].insert_one.await_args.args[0])

    session.with_transaction = AsyncMock(side_effect=commit)
    args = (RegisterRequest(full_name="Demo", email="USER@example.com",
                            password="local test password only"),
            OrganizationCreate(name="Test", slug="test"))
    return db, tables, session, args, data


async def test_smtp_to_confirmation(signup):
    db, _, session, args, data = signup
    settings = SMTPSettings(host="smtp.example.com", port=587, mode="starttls",
                            username="demo", password="demo", sender="team@example.com",
                            frontend_origin="https://app.example.com")
    with patch("smtplib.SMTP") as factory:
        smtp = factory.return_value.__enter__.return_value
        smtp.send_message.return_value = {}
        result = await AuthService.with_smtp(db, settings).register(*args)
    assert result.verification_email == "accepted"
    assert not result.user.is_verified
    smtp.send_message.assert_called_once()
    call = smtp.send_message.call_args
    assert call.kwargs["to_addrs"] == ["user@example.com"]
    link = call.args[0].get_content().splitlines()[2]
    token = parse_qs(urlsplit(link).fragment)["token"][0]
    assert token not in result.model_dump_json()
    assert token not in str(data.users.find_one())
    assert await EmailVerificationService(db).confirm(SecretStr(token))


async def test_retry_sends_once_after_commit(signup):
    db, tables, session, args, data = signup
    commit = session.with_transaction.side_effect

    async def retry(callback, **kwargs):
        await callback(session)
        await commit(callback, **kwargs)

    async def deliver(email, token):
        session.__aexit__.assert_awaited_once()
        assert data.users.find_one({"email": email}) is not None

    session.with_transaction.side_effect = retry
    mailer = AsyncMock(side_effect=deliver)
    await AuthService(db, deliver=mailer).register(*args)
    assert tables["users"].insert_one.await_count == 2
    mailer.assert_awaited_once()


@pytest.mark.parametrize("kind", ["conflict", "commit"])
async def test_no_mail_on_failure(signup, kind):
    db, tables, session, args, _ = signup
    mailer = AsyncMock()
    if kind == "conflict":
        tables["users"].insert_one.side_effect = DuplicateKeyError(
            "duplicate", 11000, {"keyPattern": {"email": 1}})
        error = RegistrationConflict
    else:
        session.with_transaction.side_effect = ConnectionFailure()
        error = ConnectionFailure
    with pytest.raises(error):
        await AuthService(db, deliver=mailer).register(*args)
    mailer.assert_not_awaited()


@pytest.mark.parametrize("kind", ["smtp", "database", "no_match"])
async def test_account_survives(signup, kind):
    db, tables, _, args, data = signup
    mailer = AsyncMock(side_effect=DeliveryError("private provider details"))
    if kind == "database":
        tables["users"].update_one.side_effect = ConnectionFailure()
    elif kind == "no_match":
        tables["users"].update_one.side_effect = None
        tables["users"].update_one.return_value = MagicMock(modified_count=0)
    result = await AuthService(db, deliver=mailer).register(*args)
    assert result.verification_email == "unconfirmed"
    assert "private" not in result.model_dump_json()
    assert data.users.count_documents({}) == 1
    assert not data.users.find_one()["is_verified"]
    assert mailer.await_count == int(kind == "smtp")


async def test_offline_default(signup):
    db, tables, _, args, _ = signup
    result = await AuthService(db).register(*args)
    assert result.verification_email == "disabled"
    tables["users"].update_one.assert_not_awaited()


async def test_configuration_required(signup, monkeypatch):
    db, tables, _, _, _ = signup
    monkeypatch.delenv("SALES_SMTP_PASSWORD", raising=False)
    with pytest.raises(ValidationError):
        AuthService.with_smtp(db)
    tables["users"].insert_one.assert_not_awaited()
