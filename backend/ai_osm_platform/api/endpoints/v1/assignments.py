from fastapi import APIRouter, Response

from ai_osm_platform.api.dependencies import AdminUser
from ai_osm_platform.db.session import DatabaseSession
from ai_osm_platform.schemas.organization import AssignmentCreate, AssignmentRead
from ai_osm_platform.services.organization import (
    create_assignment,
    delete_assignment,
    list_assignments,
)

router = APIRouter()


@router.get("/assignments", response_model=list[AssignmentRead])
def read_assignments(
    _: AdminUser,
    db: DatabaseSession,
) -> list[AssignmentRead]:
    return list_assignments(db)


@router.post("/assignments", response_model=AssignmentRead, status_code=201)
def assign_evaluator(
    request: AssignmentCreate,
    _: AdminUser,
    db: DatabaseSession,
) -> AssignmentRead:
    return create_assignment(db, request)


@router.delete("/assignments/{assignment_id}", status_code=204)
def unassign_evaluator(
    assignment_id: int,
    _: AdminUser,
    db: DatabaseSession,
) -> Response:
    delete_assignment(db, assignment_id)
    return Response(status_code=204)
