from typing import Literal

from pydantic import BaseModel, EmailStr, Field, SecretStr


class LoginRequest(BaseModel):
    email: EmailStr
    password: SecretStr


class ActivateRequest(BaseModel):
    email: EmailStr
    setup_code: str = Field(min_length=20, max_length=128)
    password: SecretStr


class CreateEvaluatorRequest(BaseModel):
    email: EmailStr


class UserSummary(BaseModel):
    email: EmailStr
    role: Literal["admin", "evaluator"]
    password_set: bool
    is_active: bool


class EvaluatorInvite(UserSummary):
    setup_code: str | None


class AccessToken(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
