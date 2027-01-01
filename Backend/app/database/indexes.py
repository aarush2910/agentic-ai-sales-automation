"""MongoDB indexes registered by the existing FastAPI lifespan."""

from pymongo import ASCENDING
from pymongo.asynchronous.database import AsyncDatabase


async def create_indexes(db: AsyncDatabase) -> None:
    """Keep startup failures visible if required constraints cannot be created."""
    await db.leads.create_index(
        [("organization_id", ASCENDING), ("email", ASCENDING)],
        unique=True,
        name="uq_leads_organization_email",
    )

    # The application normalizes emails before insertion.
    await db.users.create_index(
        [("email", ASCENDING)],
        unique=True,
        name="uq_users_email",
    )

    await db.organizations.create_index(
        [("slug", ASCENDING)],
        unique=True,
        name="uq_organizations_slug",
    )

    # One membership per pair. Reactivate an existing inactive row on rejoin.
    await db.memberships.create_index(
        [("user_id", ASCENDING), ("organization_id", ASCENDING)],
        unique=True,
        name="uq_memberships_user_organization",
    )

    # Asynchronous cleanup only. Check expiry and revocation on every refresh.
    await db.sessions.create_index(
        [("expires_at", ASCENDING)],
        expireAfterSeconds=0,
        name="ttl_sessions_expires_at",
    )
