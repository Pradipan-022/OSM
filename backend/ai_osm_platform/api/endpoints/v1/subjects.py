from fastapi import APIRouter, Response

from ai_osm_platform.api.dependencies import AdminUser
from ai_osm_platform.db.session import DatabaseSession
from ai_osm_platform.schemas.organization import (
    SubjectCreate,
    SubjectRead,
    SubjectVariantCreate,
    SubjectVariantRead,
)
from ai_osm_platform.services.organization import (
    add_subject_variant,
    create_subject,
    delete_subject,
    delete_subject_variant,
    list_subjects,
)

router = APIRouter()


@router.get("/subjects", response_model=list[SubjectRead])
def read_subjects(_: AdminUser, db: DatabaseSession) -> list[SubjectRead]:
    return list_subjects(db)


@router.post("/subjects", response_model=SubjectRead, status_code=201)
def add_subject(
    request: SubjectCreate,
    _: AdminUser,
    db: DatabaseSession,
) -> SubjectRead:
    return create_subject(db, request)


@router.delete("/subjects/{subject_id}", status_code=204)
def remove_subject(
    subject_id: int,
    _: AdminUser,
    db: DatabaseSession,
) -> Response:
    delete_subject(db, subject_id)
    return Response(status_code=204)


@router.post(
    "/subjects/{subject_id}/variants",
    response_model=SubjectVariantRead,
    status_code=201,
)
def add_variant(
    subject_id: int,
    request: SubjectVariantCreate,
    _: AdminUser,
    db: DatabaseSession,
) -> SubjectVariantRead:
    return add_subject_variant(db, subject_id, request)


@router.delete("/variants/{variant_id}", status_code=204)
def remove_variant(
    variant_id: int,
    _: AdminUser,
    db: DatabaseSession,
) -> Response:
    delete_subject_variant(db, variant_id)
    return Response(status_code=204)
