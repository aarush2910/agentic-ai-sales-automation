from datetime import UTC, datetime, timedelta

import pytest
from bson import BSON, ObjectId
from pydantic import ValidationError

from app.models.user import UserModel
from app.models.organization import OrganizationModel
from app.models.membership import MembershipModel, MembershipRole
from app.models.session import SessionModel

START = datetime(2026, 1, 1, tzinfo=UTC)
END = START + timedelta(days=1)


def user():
    return UserModel(full_name=" Alex ", email="ALEX@example.com",
                     password_hash="test-hash")


def session(**changes):
    fields = dict(user_id=ObjectId(), refresh_token_hash="test-hash",
                  created_at=START, expires_at=END)
    return SessionModel(**{**fields, **changes})


def test_user_defaults():
    u = user()
    assert u.email == "alex@example.com"
    assert u.full_name == "Alex"
    assert u.is_active and not u.is_verified
    assert u.id != user().id


@pytest.mark.parametrize("make,key", [(user, "password_hash"), (session, "refresh_token_hash")])
def test_storage_only(make, key):
    obj = make()
    assert key not in obj.model_dump()
    assert "test-hash" not in repr(obj)
    assert "test-hash" not in obj.model_dump_json()
    assert obj.to_document()[key] == "test-hash"


def test_bson_round_trip():
    u = user()
    org = OrganizationModel(name="Example", slug="example-1")
    membership = MembershipModel(user_id=u.id, organization_id=org.id)
    for obj in [u, org, membership, session(user_id=u.id)]:
        doc = BSON.encode(obj.to_document()).decode()
        restored = type(obj).model_validate(doc)
        assert restored.id == doc["_id"] == obj.id
        assert restored.model_dump(mode="json")["id"] == str(obj.id)
        assert restored.to_document() == {
            k: v.replace(tzinfo=UTC) if isinstance(v, datetime) else v
            for k, v in doc.items()
        }


def test_bad_slug():
    with pytest.raises(ValidationError):
        OrganizationModel(name="Example", slug="bad slug")


def test_roles_belong_to_memberships():
    uid = ObjectId()
    first = MembershipModel(user_id=uid, organization_id=ObjectId(), role="owner")
    second = MembershipModel(user_id=uid, organization_id=ObjectId())
    assert first.to_document()["role"] == "owner"
    assert second.role == MembershipRole.MEMBER
    with pytest.raises(ValidationError):
        MembershipModel(user_id=uid, organization_id=ObjectId(), role="superuser")


def test_expiry_boundary():
    assert session().is_valid_at(START)
    assert not session().is_valid_at(END)
    assert not session(is_revoked=True).is_valid_at(START)


def test_invalid_expiry():
    with pytest.raises(ValidationError):
        session(expires_at=START)


def test_reject_raw_token_field():
    with pytest.raises(ValidationError):
        session(refresh_token="raw")
