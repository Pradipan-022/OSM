from datetime import datetime

from pydantic import BaseModel


class ExtractedPageText(BaseModel):
    page_number: int
    text: str


class PageExtractionResponse(BaseModel):
    pages: list[ExtractedPageText]


class AnswerEvaluationSummary(BaseModel):
    id: int
    original_filename: str
    page_count: int
    approved_by: str
    created_at: datetime


class AnswerEvaluationRead(AnswerEvaluationSummary):
    extracted_text: str
    content_url: str
