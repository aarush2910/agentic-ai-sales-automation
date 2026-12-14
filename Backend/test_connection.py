import asyncio

from pymongo.errors import PyMongoError
from app.database.mongodb import create_mongo_client


async def test_connection():

    client = create_mongo_client()

    try:
        response = await client.admin.command("ping")

        print("MongoDB connected successfully!")
        print(response)

    except PyMongoError as exc:
        print("MongoDB connection failed!")
        print(type(exc).__name__)
        print(exc)

    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(test_connection())
