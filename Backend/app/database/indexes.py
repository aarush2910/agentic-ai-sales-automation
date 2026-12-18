from pymongo import ASCENDING
from pymongo.asynchronous.database import AsyncDatabase


async def create_indexes(db: AsyncDatabase) -> None:
    await db.leads.create_index(
        [
            ("organization_id", ASCENDING),
            ("email", ASCENDING)
        ],
        unique=True,
        name="uq_leads_organization_email"
    )