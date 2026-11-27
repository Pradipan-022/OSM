from fastapi import APIRouter

from ai_osm_platform.api.endpoints.v1 import (
    admin,
    answer_evaluations,
    assessments,
    assignments,
    auth,
    evaluators,
    health,
    organization,
    subjects,
)

router = APIRouter()
router.include_router(health.router, tags=["health"])
router.include_router(
    answer_evaluations.router,
    prefix="/admin/answer-evaluations",
    tags=["answer evaluation"],
)
router.include_router(assessments.router, prefix="/assessments", tags=["assessments"])
router.include_router(auth.router, prefix="/auth", tags=["authentication"])
router.include_router(admin.router, prefix="/admin", tags=["administration"])
router.include_router(
    organization.router,
    prefix="/admin",
    tags=["organization profile"],
)
router.include_router(subjects.router, prefix="/admin", tags=["subjects and variants"])
router.include_router(
    assignments.router,
    prefix="/admin",
    tags=["evaluator assignments"],
)
router.include_router(
    evaluators.router,
    prefix="/evaluators",
    tags=["evaluator workspace"],
)
