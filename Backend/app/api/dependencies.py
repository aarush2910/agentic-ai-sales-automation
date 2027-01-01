from typing import Annotated

from bson import ObjectId
from fastapi import Depends, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.asynchronous.database import AsyncDatabase

from app.core.access_tokens import AccessIdentity, InvalidAccessToken, verify_access_token
from app.repositories.lead_repository import LeadRepository
from app.repositories.membership_repository import MembershipRepository
from app.repositories.organization_repository import OrganizationRepository
from app.repositories.session_repository import SessionRepository
from app.repositories.user_repository import UserRepository
from app.services.lead_service import LeadService


async def get_database(request: Request) -> AsyncDatabase:
    return request.app.state.database


DatabaseDep = Annotated[AsyncDatabase, Depends(get_database)]


def get_lead_repository(db: DatabaseDep) -> LeadRepository:
    return LeadRepository(db)


LeadRepositoryDep = Annotated[LeadRepository, Depends(get_lead_repository)]


def get_lead_service(repository: LeadRepositoryDep) -> LeadService:
    return LeadService(repository)


LeadServiceDep = Annotated[LeadService, Depends(get_lead_service)]

bearer = HTTPBearer(auto_error=False, bearerFormat="JWT", scheme_name="AccessToken")


def _unauthorized() -> HTTPException:
    return HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})


async def get_current_identity(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    db: DatabaseDep,
) -> AccessIdentity:
    if credentials is None:
        raise _unauthorized()
    try:
        identity = verify_access_token(credentials.credentials)
    except InvalidAccessToken:
        raise _unauthorized() from None

    session = await SessionRepository(db).get_active(identity.session_id, identity.user_id)
    if session is None:
        raise _unauthorized()
    user = await UserRepository(db).get_active_by_id(identity.user_id)
    if user is None or not user.is_verified:
        raise _unauthorized()
    return identity


CurrentIdentityDep = Annotated[AccessIdentity, Depends(get_current_identity)]


async def get_current_organization_id(
    identity: CurrentIdentityDep,
    db: DatabaseDep,
    organization_id: Annotated[str, Query(description="Workspace ID from registration")],
) -> ObjectId:
    if not ObjectId.is_valid(organization_id):
        raise HTTPException(422, "Invalid organization ID")
    workspace_id = ObjectId(organization_id)
    member = await MembershipRepository(db).get_active(
        user_id=identity.user_id, organization_id=workspace_id
    )
    if member is None:
        raise HTTPException(403, "Organization access denied")
    workspace = await OrganizationRepository(db).get_active_by_id(workspace_id)
    if workspace is None:
        raise HTTPException(403, "Organization access denied")
    return workspace.id


CurrentOrganizationDep = Annotated[ObjectId, Depends(get_current_organization_id)]
