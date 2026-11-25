from fastapi import APIRouter, HTTPException, status

from ai_osm_platform.api.dependencies import CurrentUser
from ai_osm_platform.db.session import DatabaseSession
from ai_osm_platform.schemas.organization import EvaluatorAssignmentRead
from ai_osm_platform.services.organization import list_evaluator_assignments

router = APIRouter()


@router.get("/assignments", response_model=list[EvaluatorAssignmentRead])
def my_assignments(
    user: CurrentUser,
    db: DatabaseSession,
) -> list[EvaluatorAssignmentRead]:
    if user.role != "evaluator":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Evaluator access required.",
        )
    return list_evaluator_assignments(db, user.email)
