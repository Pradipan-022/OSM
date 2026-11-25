from fastapi import APIRouter

from ai_osm_platform.api.dependencies import AdminUser
from ai_osm_platform.db.session import DatabaseSession
from ai_osm_platform.schemas.organization import (
    OrganizationProfileRead,
    OrganizationProfileUpdate,
)
from ai_osm_platform.services.organization import get_profile, save_profile

router = APIRouter()


@router.get("/profile", response_model=OrganizationProfileRead | None)
def read_profile(
    _: AdminUser,
    db: DatabaseSession,
) -> OrganizationProfileRead | None:
    return get_profile(db)


@router.put("/profile", response_model=OrganizationProfileRead)
def update_profile(
    request: OrganizationProfileUpdate,
    _: AdminUser,
    db: DatabaseSession,
) -> OrganizationProfileRead:
    return save_profile(db, request)
