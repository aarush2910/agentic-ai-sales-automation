from unittest.mock import AsyncMock, MagicMock

import pytest
from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.models.membership import MembershipModel, MembershipRole
from app.models.organization import OrganizationModel
from app.repositories.membership_repository import DuplicateMembershipError, MembershipRepository
from app.repositories.organization_repository import DuplicateSlugError, OrganizationRepository

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def db():
    return {"organizations": AsyncMock(), "memberships": AsyncMock()}


@pytest.fixture
def org():
    return OrganizationModel(name="North Sales", slug="north-sales")


@pytest.fixture
def member(org):
    return MembershipModel(user_id=ObjectId(), organization_id=org.id, role=MembershipRole.ADMIN)


@pytest.mark.parametrize("kind", ["org", "member"])
@pytest.mark.parametrize("case", ["success", "duplicate", "other_key", "unacknowledged"])
async def test_insert(db, org, member, kind, case):
    if kind == "org":
        repo, model = OrganizationRepository(db), org
        pattern, error = {"slug": 1}, DuplicateSlugError
    else:
        repo, model = MembershipRepository(db), member
        pattern, error = {"user_id": 1, "organization_id": 1}, DuplicateMembershipError
    insert = repo.collection.insert_one
    session = MagicMock()
    insert.return_value = MagicMock(acknowledged=case != "unacknowledged")
    if case in ("duplicate", "other_key"):
        if case == "other_key":
            pattern, error = {"_id": 1}, DuplicateKeyError
        insert.side_effect = DuplicateKeyError("duplicate", 11000, {"keyPattern": pattern})
        with pytest.raises(error):
            await repo.create(model, session=session)
    elif case == "unacknowledged":
        with pytest.raises(RuntimeError):
            await repo.create(model, session=session)
    else:
        assert await repo.create(model, session=session) == model
        insert.assert_awaited_once_with(model.to_document(), session=session)


async def test_slug(db, org):
    repo = OrganizationRepository(db)
    repo.collection.find_one.return_value = org.to_document()
    assert await repo.get_active_by_slug(" NORTH-SALES ") == org
    repo.collection.find_one.assert_awaited_once_with({"slug": org.slug, "is_active": True})


@pytest.mark.parametrize("active", [True, False])
async def test_organization_by_id(db, org, active):
    repo = OrganizationRepository(db)
    repo.collection.find_one.return_value = org.to_document() if active else None
    assert await repo.get_active_by_id(org.id) == (org if active else None)
    repo.collection.find_one.assert_awaited_once_with({"_id": org.id, "is_active": True})


async def test_role_is_scoped_to_user_and_organization(db, member):
    repo = MembershipRepository(db)
    other = MembershipModel(user_id=member.user_id, organization_id=ObjectId())
    inactive = MembershipModel(user_id=member.user_id, organization_id=ObjectId(), is_active=False)
    rows = [item.to_document() for item in (member, other, inactive)]

    def lookup(query):
        return next((row for row in rows if all(row[k] == v for k, v in query.items())), None)

    repo.collection.find_one.side_effect = lookup
    for item in (member, other, inactive):
        result = await repo.get_active(user_id=item.user_id, organization_id=item.organization_id)
        assert result == (item if item.is_active else None)
    assert await repo.get_active(user_id=ObjectId(), organization_id=member.organization_id) is None
    assert await repo.get_active(user_id=member.user_id, organization_id=ObjectId()) is None


@pytest.mark.parametrize("matched", [True, False])
async def test_rejoin(db, member, matched):
    repo = MembershipRepository(db)
    update = repo.collection.find_one_and_update
    ids = {"user_id": member.user_id, "organization_id": member.organization_id}
    update.return_value = dict(member.to_document(), role="member") if matched else None
    result = await repo.reactivate_as_member(**ids)
    query, changes = update.await_args.args
    assert query == {**ids, "is_active": False}
    assert update.await_args.kwargs == {"return_document": ReturnDocument.AFTER}
    fields = changes["$set"]
    assert fields["role"] == "member" and fields["is_active"] is True
    assert fields["joined_at"].tzinfo is not None
    if matched:
        assert result.role == MembershipRole.MEMBER
    else:
        assert result is None
