from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.core.deps import DbSession, require_roles
from app.core.logging import get_logger
from app.models.application import Application
from app.models.job import Job
from app.models.user import User, UserRole
from app.services.ai_client import ai_client

router = APIRouter(prefix="/ai", tags=["ai-bridge"])
logger = get_logger(__name__)


class ScoreJobRequest(BaseModel):
    job_id: int
    persist: bool = True


class FilterRequest(BaseModel):
    job_id: int
    skills: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    min_score: float | None = None


@router.post("/score-job/{job_id}")
def score_job_applicants(
    job_id: int,
    db: DbSession,
    persist: bool = True,
    user: User = Depends(require_roles(UserRole.RECRUITER)),
) -> dict:
    logger.info(
        "Score job started job_id=%s recruiter_id=%s persist=%s",
        job_id,
        user.id,
        persist,
    )
    job = db.get(Job, job_id)
    if not job:
        logger.warning("Score job failed — job not found job_id=%s", job_id)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    if user.role != UserRole.ADMIN and job.recruiter_id != user.id:
        logger.warning("Score job forbidden job_id=%s requester=%s", job_id, user.id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your job post")

    applications = list(
        db.scalars(
            select(Application)
            .options(joinedload(Application.candidate))
            .where(Application.job_id == job_id)
        )
        .unique()
        .all()
    )
    if not applications:
        logger.info("Score job — no applicants yet job_id=%s", job_id)
        return {"job_id": job_id, "results": [], "message": "No applicants yet"}

    logger.debug("Score job — loading %s applicants for AI", len(applications))
    job_payload = {
        "title": job.title,
        "description": job.description,
        "required_skills": job.required_skills or "",
        "required_tools": job.required_tools or "",
        "position": job.position or "",
    }
    candidates_payload = [
        {
            "application_id": app.id,
            "candidate_id": app.candidate_id,
            "full_name": app.candidate.full_name if app.candidate else "",
            "skills": (app.candidate.skills if app.candidate else "") or "",
            "tools": (app.candidate.tools if app.candidate else "") or "",
            "resume_text": (app.candidate.resume_text if app.candidate else "") or "",
            "headline": (app.candidate.headline if app.candidate else "") or "",
        }
        for app in applications
    ]

    try:
        logger.info("Calling AI service to score %s candidates job_id=%s", len(candidates_payload), job_id)
        result = ai_client.score_candidates(job_payload, candidates_payload)
    except Exception as exc:
        logger.error("AI service unavailable job_id=%s error=%s", job_id, exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI service unavailable: {exc}",
        ) from exc

    if persist:
        score_map = {
            item["application_id"]: item
            for item in result.get("results", [])
            if "application_id" in item
        }
        updated = 0
        for app in applications:
            scored = score_map.get(app.id)
            if scored:
                app.ai_score = float(scored.get("score", 0))
                app.ai_notes = scored.get("notes")
                updated += 1
        db.commit()
        logger.info("Persisted AI scores count=%s job_id=%s", updated, job_id)

    logger.info(
        "Score job done job_id=%s results=%s",
        job_id,
        len(result.get("results", [])),
    )
    return result


@router.post("/filter-applicants")
def filter_applicants(
    payload: FilterRequest,
    db: DbSession,
    user: User = Depends(require_roles(UserRole.RECRUITER)),
) -> dict:
    logger.info(
        "Filter applicants job_id=%s recruiter_id=%s skills=%s tools=%s min_score=%s",
        payload.job_id,
        user.id,
        payload.skills,
        payload.tools,
        payload.min_score,
    )
    job = db.get(Job, payload.job_id)
    if not job:
        logger.warning("Filter applicants failed — job not found job_id=%s", payload.job_id)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    if user.role != UserRole.ADMIN and job.recruiter_id != user.id:
        logger.warning("Filter applicants forbidden job_id=%s requester=%s", payload.job_id, user.id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your job post")

    applications = list(
        db.scalars(
            select(Application)
            .options(joinedload(Application.candidate))
            .where(Application.job_id == payload.job_id)
        )
        .unique()
        .all()
    )
    logger.debug("Filter applicants — %s applications loaded", len(applications))
    candidates_payload = [
        {
            "application_id": app.id,
            "candidate_id": app.candidate_id,
            "full_name": app.candidate.full_name if app.candidate else "",
            "skills": (app.candidate.skills if app.candidate else "") or "",
            "tools": (app.candidate.tools if app.candidate else "") or "",
            "score": app.ai_score or 0,
        }
        for app in applications
    ]

    try:
        result = ai_client.filter_candidates(
            candidates_payload,
            skills=payload.skills,
            tools=payload.tools,
            min_score=payload.min_score,
        )
        logger.info(
            "Filter applicants done job_id=%s matched=%s",
            payload.job_id,
            result.get("count", len(result.get("results", []))),
        )
        return result
    except Exception as exc:
        logger.error("AI filter unavailable job_id=%s error=%s", payload.job_id, exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI service unavailable: {exc}",
        ) from exc
