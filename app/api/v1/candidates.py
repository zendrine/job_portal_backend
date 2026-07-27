from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.deps import CurrentUser, DbSession, require_roles
from app.core.logging import get_logger
from app.models.user import User, UserRole
from app.schemas.auth import CandidateProfileUpdate, UserPublic

router = APIRouter(prefix="/candidates", tags=["candidates"])
logger = get_logger(__name__)


@router.get("", response_model=list[UserPublic])
def list_candidates(
    db: DbSession,
    user: User = Depends(require_roles(UserRole.RECRUITER)),
    skills: str | None = Query(default=None),
    tools: str | None = Query(default=None),
    q: str | None = Query(default=None),
) -> list[User]:
    logger.info(
        "List candidates recruiter_id=%s filters skills=%s tools=%s q=%s",
        user.id,
        skills,
        tools,
        q,
    )
    stmt = select(User).where(User.role == UserRole.CANDIDATE, User.is_active.is_(True))

    if q:
        like = f"%{q}%"
        stmt = stmt.where((User.full_name.ilike(like)) | (User.headline.ilike(like)))

    candidates = list(db.scalars(stmt).all())

    def _match(haystack: str | None, needles: str) -> bool:
        if not haystack:
            return False
        hay = {x.strip().lower() for x in haystack.split(",") if x.strip()}
        need = {x.strip().lower() for x in needles.split(",") if x.strip()}
        return bool(hay & need)

    if skills:
        candidates = [c for c in candidates if _match(c.skills, skills)]
    if tools:
        candidates = [c for c in candidates if _match(c.tools, tools)]

    logger.info("List candidates returning count=%s", len(candidates))
    return candidates


@router.patch("/me", response_model=UserPublic)
def update_my_profile(
    payload: CandidateProfileUpdate,
    db: DbSession,
    user: User = Depends(require_roles(UserRole.CANDIDATE)),
) -> User:
    updates = payload.model_dump(exclude_unset=True)
    logger.info("Update candidate profile user_id=%s fields=%s", user.id, list(updates.keys()))
    for key, value in updates.items():
        setattr(user, key, value)
    db.commit()
    db.refresh(user)
    logger.info("Candidate profile updated user_id=%s", user.id)
    return user


@router.get("/me", response_model=UserPublic)
def my_profile(user: CurrentUser) -> User:
    logger.debug("Get candidate profile user_id=%s", user.id)
    return user
