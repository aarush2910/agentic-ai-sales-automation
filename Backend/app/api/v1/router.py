from fastapi import APIRouter
from app.api.v1.endpoints import auth
from app.api.v1.endpoints import leads
from app.api.v1.endpoints import health

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(leads.router)
api_router.include_router(auth.router)
