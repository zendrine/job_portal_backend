from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.core.deps import CurrentUser, DbSession, require_roles
from app.core.logging import get_logger
from app.models.application import Application, ApplicationStatus
from app.models.job import Job
from app.models.user import User, UserRole
from app.schemas.application import ApplicationCreate, ApplicationDetail, ApplicationPublic

router = APIRouter(prefix="/applications", tags=["applications"])
logger = get_logger(__name__)


@router.post("", response_model=ApplicationPublic, status_code=status.HTTP_201_CREATED)
def apply(
    payload: ApplicationCreate,
    db: DbSession,
    user: User = Depends(require_roles(UserRole.CANDIDATE)),
) -> Application:
    logger.info(
        "Apply started candidate_id=%s job_id=%s",
        user.id,
        payload.job_id,
    )
    job = db.get(Job, payload.job_id)
    if not job:
        logger.warning("Apply failed — job not found job_id=%s", payload.job_id)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    existing = db.scalar(
        select(Application).where(
            Application.job_id == payload.job_id,
            Application.candidate_id == user.id,
        )
    )
    if existing:
        logger.warning(
            "Apply rejected — already applied candidate_id=%s job_id=%s application_id=%s",
            user.id,
            payload.job_id,
            existing.id,
        )
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Already applied")

    application = Application(
        job_id=payload.job_id,
        candidate_id=user.id,
        cover_letter=payload.cover_letter,
        status=ApplicationStatus.APPLIED,
    )
    db.add(application)
    db.commit()
    db.refresh(application)
    logger.info(
        "Application saved application_id=%s job_id=%s candidate_id=%s recruiter_id=%s status=%s",
        application.id,
        application.job_id,
        application.candidate_id,
        job.recruiter_id,
        application.status.value if hasattr(application.status, "value") else application.status,
    )
    return application


@router.get("/mine", response_model=list[ApplicationDetail])
def my_applications(
    db: DbSession,
    user: User = Depends(require_roles(UserRole.CANDIDATE)),
) -> list[Application]:
    logger.info("Listing my applications candidate_id=%s", user.id)
    stmt = (
        select(Application)
        .options(joinedload(Application.job))
        .where(Application.candidate_id == user.id)
        .order_by(Application.created_at.desc())
    )
    apps = list(db.scalars(stmt).unique().all())
    logger.info("My applications count=%s candidate_id=%s", len(apps), user.id)
    return apps


@router.get("/job/{job_id}", response_model=list[ApplicationDetail])
def applicants_for_job(
    job_id: int,
    db: DbSession,
    user: User = Depends(require_roles(UserRole.RECRUITER)),
) -> list[Application]:
    logger.info("Listing applicants job_id=%s recruiter_id=%s", job_id, user.id)
    job = db.get(Job, job_id)
    if not job:
        logger.warning("Applicants list failed — job not found job_id=%s", job_id)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    if user.role != UserRole.ADMIN and job.recruiter_id != user.id:
        logger.warning(
            "Applicants list forbidden job_id=%s owner_recruiter_id=%s requester_id=%s",
            job_id,
            job.recruiter_id,
            user.id,
        )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your job post")

    stmt = (
        select(Application)
        .options(joinedload(Application.candidate))
        .where(Application.job_id == job_id)
        .order_by(Application.ai_score.desc().nullslast(), Application.created_at.desc())
    )
    apps = list(db.scalars(stmt).unique().all())
    logger.info(
        "Applicants found count=%s job_id=%s candidate_ids=%s",
        len(apps),
        job_id,
        [a.candidate_id for a in apps],
    )
    return apps


@router.get("/{application_id}", response_model=ApplicationDetail)
def get_application(
    application_id: int,
    db: DbSession,
    user: CurrentUser,
) -> Application:
    logger.info("Get application application_id=%s user_id=%s role=%s", application_id, user.id, user.role)
    application = db.scalar(
        select(Application)
        .options(joinedload(Application.candidate), joinedload(Application.job))
        .where(Application.id == application_id)
    )
    if not application:
        logger.warning("Application not found application_id=%s", application_id)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")

    if user.role == UserRole.CANDIDATE and application.candidate_id != user.id:
        logger.warning("Get application forbidden — not owner application_id=%s", application_id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your application")
    if user.role == UserRole.RECRUITER:
        if not application.job or application.job.recruiter_id != user.id:
            logger.warning("Get application forbidden — not recruiter's job application_id=%s", application_id)
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your applicant")

    logger.debug("Application returned application_id=%s status=%s", application.id, application.status)
    return application
