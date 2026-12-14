from pymongo import AsyncMongoClient

from app.core.config import get_settings


def create_mongo_client() -> AsyncMongoClient:

    settings = get_settings()

    return AsyncMongoClient(
        settings.MONGODB_URL.get_secret_value(),
        serverSelectionTimeoutMS=30000,
        connectTimeoutMS=20000,
        timeoutMS=60000,
        maxPoolSize=20,
        tz_aware=True
    )
