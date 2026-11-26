from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SourceRegion(BaseModel):
    page_number: int
    x: float
    y: float
    width: float
    height: float


class RubricCriterion(BaseModel):
    criterion: str = Field(min_length=1, max_length=1000)
    marks: int | None = Field(ge=0)


class GeneratedQuestion(BaseModel):
    question_label: str = Field(min_length=1, max_length=100)
    question_text: str = Field(min_length=1, max_length=10000)
    answer_text: str = Field(min_length=1, max_length=30000)
    rubric: list[RubricCriterion]
    total_marks: int | None = Field(ge=0)
    source_regions: list[SourceRegion] = Field(default_factory=list)


class GeneratedAnswerDocument(BaseModel):
    questions: list[GeneratedQuestion] = Field(min_length=1, max_length=250)


class AssessmentAssetRead(BaseModel):
    id: int
    role: Literal["question_paper", "context"]
    original_filename: str
    content_type: str
    size_bytes: int
    preview_content_type: str | None
    preview_url: str | None


class AnswerItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    position: int
    question_label: str
    question_text: str
    answer_text: str
    rubric: list[RubricCriterion]
    total_marks: int | None
    source_regions: list[SourceRegion]


class AnswerSetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    version: int
    status: Literal["draft", "reviewed", "published", "superseded"]
    context_text: str
    model_name: str
    generated_by: str
    reviewed_by: str | None
    published_by: str | None
    created_at: datetime
    reviewed_at: datetime | None
    published_at: datetime | None
    items: list[AnswerItemRead]


class AssessmentSummary(BaseModel):
    id: int
    title: str
    variant_id: int
    subject_name: str
    variant_code: str
    created_by: str
    created_at: datetime
    latest_version: int | None
    status: str | None


class AssessmentRead(BaseModel):
    id: int
    title: str
    variant_id: int
    subject_name: str
    variant_code: str
    context_text: str
    created_by: str
    created_at: datetime
    assets: list[AssessmentAssetRead]
    answer_sets: list[AnswerSetRead]


class AssessmentUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    context_text: str


class AssessmentDeleteResult(BaseModel):
    storage_cleanup_complete: bool


class AnswerItemUpdate(BaseModel):
    id: int
    answer_text: str = Field(min_length=1, max_length=30000)
    rubric: list[RubricCriterion]
    total_marks: int | None = Field(ge=0)


class AnswerSetUpdate(BaseModel):
    items: list[AnswerItemUpdate] = Field(min_length=1, max_length=250)
