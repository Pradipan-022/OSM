from fastapi import APIRouter

from ai_osm_platform.api.dependencies import AdminUser
from ai_osm_platform.db.session import DatabaseSession
from ai_osm_platform.schemas.auth import (
    CreateEvaluatorRequest,
    EvaluatorInvite,
    UserSummary,
)
from ai_osm_platform.services.auth import (
    create_evaluator,
    deactivate_evaluator,
    get_evaluators,
)

router = APIRouter()


@router.get("/evaluators", response_model=list[UserSummary])
def list_evaluators(_: AdminUser, db: DatabaseSession) -> list[UserSummary]:
    return get_evaluators(db)


@router.post(
    "/evaluators",
    response_model=EvaluatorInvite,
    status_code=201,
)
def invite_evaluator(
    request: CreateEvaluatorRequest,
    _: AdminUser,
    db: DatabaseSession,
) -> EvaluatorInvite:
    return create_evaluator(db, str(request.email))


@router.delete("/evaluators/{email}", response_model=UserSummary)
def remove_evaluator(email: str, _: AdminUser, db: DatabaseSession) -> UserSummary:
    return deactivate_evaluator(db, email)
