from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select

from app.core.deps import CurrentUser, DbSession, require_roles
from app.core.logging import get_logger
from app.models.job import Job
from app.models.user import User, UserRole
from app.schemas.job import JobCreate, JobPublic, JobUpdate

router = APIRouter(prefix="/jobs", tags=["jobs"])
logger = get_logger(__name__)


@router.post("", response_model=JobPublic, status_code=status.HTTP_201_CREATED)
def create_job(
    payload: JobCreate,
    db: DbSession,
    user: User = Depends(require_roles(UserRole.RECRUITER)),
) -> Job:
    logger.info(
        "Create job started recruiter_id=%s title=%s company=%s",
        user.id,
        payload.title,
        payload.company,
    )
    job = Job(**payload.model_dump(), recruiter_id=user.id)
    db.add(job)
    db.commit()
    db.refresh(job)
    logger.info("Job created job_id=%s recruiter_id=%s title=%s", job.id, job.recruiter_id, job.title)
    return job


@router.get("", response_model=list[JobPublic])
def list_jobs(
    db: DbSession,
    user: CurrentUser,
    skills: str | None = Query(default=None, description="Comma-separated skills filter"),
    tools: str | None = Query(default=None),
    position: str | None = Query(default=None),
    q: str | None = Query(default=None, description="Search title/company"),
) -> list[Job]:
    logger.info(
        "List jobs user_id=%s role=%s filters skills=%s tools=%s position=%s q=%s",
        user.id,
        user.role,
        skills,
        tools,
        position,
        q,
    )
    stmt = select(Job).order_by(Job.created_at.desc())

    # Recruiters see only their own posts; candidates/admins see all
    if user.role == UserRole.RECRUITER:
        stmt = stmt.where(Job.recruiter_id == user.id)
        logger.debug("Recruiter scope — only jobs for recruiter_id=%s", user.id)

    if position:
        stmt = stmt.where(Job.position.ilike(f"%{position}%"))
    if q:
        like = f"%{q}%"
        stmt = stmt.where((Job.title.ilike(like)) | (Job.company.ilike(like)))

    jobs = list(db.scalars(stmt).all())

    def _match_csv(haystack: str | None, needles: str) -> bool:
        if not haystack:
            return False
        hay = {x.strip().lower() for x in haystack.split(",") if x.strip()}
        need = {x.strip().lower() for x in needles.split(",") if x.strip()}
        return bool(hay & need)

    if skills:
        jobs = [j for j in jobs if _match_csv(j.required_skills, skills)]
    if tools:
        jobs = [j for j in jobs if _match_csv(j.required_tools, tools)]

    logger.info("List jobs returning count=%s user_id=%s", len(jobs), user.id)
    return jobs


@router.get("/{job_id}", response_model=JobPublic)
def get_job(job_id: int, db: DbSession, user: CurrentUser) -> Job:
    logger.info("Get job job_id=%s user_id=%s", job_id, user.id)
    job = db.get(Job, job_id)
    if not job:
        logger.warning("Job not found job_id=%s", job_id)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    if user.role == UserRole.RECRUITER and job.recruiter_id != user.id:
        logger.warning(
            "Get job forbidden job_id=%s owner=%s requester=%s",
            job_id,
            job.recruiter_id,
            user.id,
        )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your job post")
    return job


@router.patch("/{job_id}", response_model=JobPublic)
def update_job(
    job_id: int,
    payload: JobUpdate,
    db: DbSession,
    user: User = Depends(require_roles(UserRole.RECRUITER)),
) -> Job:
    logger.info("Update job job_id=%s recruiter_id=%s", job_id, user.id)
    job = db.get(Job, job_id)
    if not job:
        logger.warning("Update job failed — not found job_id=%s", job_id)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    if user.role != UserRole.ADMIN and job.recruiter_id != user.id:
        logger.warning("Update job forbidden job_id=%s requester=%s", job_id, user.id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your job post")

    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setattr(job, key, value)
    db.commit()
    db.refresh(job)
    logger.info("Job updated job_id=%s fields=%s", job.id, list(updates.keys()))
    return job
