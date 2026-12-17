from fastapi import APIRouter

from app.api.dependencies import DatabaseDep


router = APIRouter(
    prefix="/health",
    tags=["Health"]
)


@router.get("")
async def health_check():
    return {"status": "healthy"}


@router.get("/db")
async def database_health(db: DatabaseDep):
    await db.command("ping")

    return {
        "status": "connected",
        "database": db.name
    }
