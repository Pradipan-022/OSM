import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ai_osm_platform.core.config import JWT_LIFETIME_MINUTES, JWT_SECRET
from ai_osm_platform.db.models import User
from ai_osm_platform.schemas.auth import (
    AccessToken,
    ActivateRequest,
    EvaluatorInvite,
    LoginRequest,
    UserSummary,
)
from ai_osm_platform.services.passwords import (
    hash_password,
    validate_password,
    verify_password,
)


def _hash_setup_code(setup_code: str) -> str:
    return hashlib.sha256(setup_code.encode("utf-8")).hexdigest()


def make_access_token(user: User) -> AccessToken:
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": user.email,
            "role": user.role,
            "iat": now,
            "exp": now + timedelta(minutes=JWT_LIFETIME_MINUTES),
        },
        JWT_SECRET,
        algorithm="HS256",
    )
    return AccessToken(access_token=token)


def user_summary(user: User) -> UserSummary:
    return UserSummary(
        email=user.email,
        role=user.role,
        password_set=user.password_hash is not None,
        is_active=user.is_active,
    )


def authenticate(db: Session, request: LoginRequest) -> AccessToken:
    email = str(request.email).strip().lower()
    user = db.get(User, email)
    password = request.password.get_secret_value()
    if (
        user is None
        or not user.is_active
        or user.password_hash is None
        or not verify_password(password, user.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email or password is incorrect.",
        )
    return make_access_token(user)


def activate_evaluator(db: Session, request: ActivateRequest) -> UserSummary:
    email = str(request.email).strip().lower()
    password = validate_password(request.password.get_secret_value())
    setup_code_hash = _hash_setup_code(request.setup_code)
    user = db.get(User, email)
    if (
        user is None
        or user.role != "evaluator"
        or not user.is_active
        or user.password_hash is not None
        or user.setup_code_hash is None
        or not secrets.compare_digest(user.setup_code_hash, setup_code_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The evaluator invitation is invalid or has already been used.",
        )

    result = db.execute(
        update(User)
        .where(
            User.email == email,
            User.role == "evaluator",
            User.password_hash.is_(None),
            User.setup_code_hash == setup_code_hash,
        )
        .values(password_hash=hash_password(password), setup_code_hash=None)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The evaluator invitation is invalid or has already been used.",
        )

    db.commit()
    db.refresh(user)
    return user_summary(user)


def create_evaluator(db: Session, email: str) -> EvaluatorInvite:
    email = email.strip().lower()
    user = db.get(User, email)
    setup_code: str | None = None
    if user is not None:
        if user.role != "evaluator" or user.is_active:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An active account with this email already exists.",
            )
        user.is_active = True
        if user.password_hash is None:
            setup_code = secrets.token_urlsafe(32)
            user.setup_code_hash = _hash_setup_code(setup_code)
    else:
        setup_code = secrets.token_urlsafe(32)
        user = User(
            email=email,
            role="evaluator",
            setup_code_hash=_hash_setup_code(setup_code),
        )
        db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from None

    return EvaluatorInvite(
        email=user.email,
        role=user.role,
        password_set=user.password_hash is not None,
        is_active=user.is_active,
        setup_code=setup_code,
    )


def deactivate_evaluator(db: Session, email: str) -> UserSummary:
    email = email.strip().lower()
    user = db.get(User, email)
    if user is None or user.role != "evaluator":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evaluator account not found.",
        )
    if user.is_active:
        user.is_active = False
        db.commit()
        db.refresh(user)
    return user_summary(user)


def get_evaluators(db: Session) -> list[UserSummary]:
    users = db.scalars(
        select(User).where(User.role == "evaluator").order_by(User.email)
    ).all()
    return [user_summary(user) for user in users]
