from typing import Annotated
from fastapi import Request, Depends
from pymongo.asynchronous.database import AsyncDatabase


async def get_database(request: Request) -> AsyncDatabase:
    return request.app.state.database


DatabaseDep = Annotated[
    AsyncDatabase, Depends(get_database)
]