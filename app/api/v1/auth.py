from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select

from app.core.deps import CurrentUser, DbSession
from app.core.logging import get_logger
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User, UserRole
from app.schemas.auth import TokenResponse, UserPublic, UserSignup

router = APIRouter(prefix="/auth", tags=["auth"])
logger = get_logger(__name__)


@router.post("/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: UserSignup, db: DbSession) -> TokenResponse:
    logger.info("Signup started email=%s role=%s", payload.email.lower(), payload.role)
    if payload.role == UserRole.ADMIN:
        logger.warning("Signup blocked — admin self-registration email=%s", payload.email.lower())
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin accounts cannot be self-registered",
        )

    existing = db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing:
        logger.warning("Signup conflict — email already registered email=%s", payload.email.lower())
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(str(user.id), user.role.value)
    logger.info("Signup success user_id=%s email=%s role=%s", user.id, user.email, user.role)
    return TokenResponse(
        access_token=token,
        role=user.role,
        user_id=user.id,
        full_name=user.full_name,
    )


@router.post("/login", response_model=TokenResponse)
def login(
    db: DbSession,
    form_data: OAuth2PasswordRequestForm = Depends(),
) -> TokenResponse:
    email = form_data.username.lower()
    logger.info("Login attempt email=%s", email)
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(form_data.password, user.hashed_password):
        logger.warning("Login failed — invalid credentials email=%s", email)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    if not user.is_active:
        logger.warning("Login failed — account disabled user_id=%s email=%s", user.id, email)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled")

    token = create_access_token(str(user.id), user.role.value)
    logger.info("Login success user_id=%s email=%s role=%s", user.id, user.email, user.role)
    return TokenResponse(
        access_token=token,
        role=user.role,
        user_id=user.id,
        full_name=user.full_name,
    )


@router.get("/me", response_model=UserPublic)
def me(user: CurrentUser) -> User:
    logger.debug("Auth /me user_id=%s role=%s", user.id, user.role)
    return user
