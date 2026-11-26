from pydantic import BaseModel, EmailStr, Field, field_validator


class OrganizationProfileUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=200)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Organization name cannot be empty.")
        return normalized


class OrganizationProfileRead(BaseModel):
    id: int
    name: str


class SubjectVariantCreate(BaseModel):
    code: str = Field(min_length=1, max_length=32)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("Variant code cannot be empty.")
        return normalized


class SubjectVariantRead(BaseModel):
    id: int
    code: str


class SubjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    variants: list[str] = Field(
        default_factory=lambda: ["A", "B", "C", "D"],
        min_length=1,
        max_length=32,
    )

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Subject name cannot be empty.")
        return normalized

    @field_validator("variants")
    @classmethod
    def normalize_variants(cls, values: list[str]) -> list[str]:
        normalized = [value.strip().upper() for value in values]
        if any(not value or len(value) > 32 for value in normalized):
            raise ValueError("Variant codes must contain 1 to 32 characters.")
        if len(set(normalized)) != len(normalized):
            raise ValueError("Variant codes must be unique within a subject.")
        return normalized


class SubjectRead(BaseModel):
    id: int
    name: str
    variants: list[SubjectVariantRead]


class AssignmentCreate(BaseModel):
    evaluator_email: EmailStr
    variant_id: int = Field(gt=0)

    @field_validator("evaluator_email")
    @classmethod
    def normalize_evaluator_email(cls, value: EmailStr) -> str:
        return value.strip().lower()


class AssignmentRead(BaseModel):
    id: int
    evaluator_email: str
    evaluator_active: bool
    subject_id: int
    subject_name: str
    variant_id: int
    variant_code: str


class EvaluatorAssignmentRead(BaseModel):
    id: int
    variant_id: int
    subject_name: str
    variant_code: str
