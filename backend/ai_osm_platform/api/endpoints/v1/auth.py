from fastapi import APIRouter

from ai_osm_platform.api.dependencies import CurrentUser
from ai_osm_platform.db.session import DatabaseSession
from ai_osm_platform.schemas.auth import (
    AccessToken,
    ActivateRequest,
    LoginRequest,
    UserSummary,
)
from ai_osm_platform.services.auth import (
    activate_evaluator,
    authenticate,
    user_summary,
)

router = APIRouter()


@router.post("/login", response_model=AccessToken)
def login(request: LoginRequest, db: DatabaseSession) -> AccessToken:
    return authenticate(db, request)


@router.post("/activate", response_model=UserSummary)
def activate(request: ActivateRequest, db: DatabaseSession) -> UserSummary:
    return activate_evaluator(db, request)


@router.get("/me", response_model=UserSummary)
def current_user(user: CurrentUser) -> UserSummary:
    return user_summary(user)
