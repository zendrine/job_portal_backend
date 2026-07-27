from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.application import ApplicationStatus
from app.schemas.auth import UserPublic
from app.schemas.job import JobPublic


class ApplicationCreate(BaseModel):
    job_id: int
    cover_letter: str | None = Field(default=None, max_length=5000)


class ApplicationPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int
    candidate_id: int
    cover_letter: str | None
    status: ApplicationStatus
    ai_score: float | None
    ai_notes: str | None
    created_at: datetime


class ApplicationDetail(ApplicationPublic):
    candidate: UserPublic | None = None
    job: JobPublic | None = None
