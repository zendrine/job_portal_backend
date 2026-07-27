from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class JobCreate(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    description: str = Field(min_length=10)
    company: str = Field(min_length=1, max_length=255)
    location: str = "Remote"
    required_skills: str | None = None
    required_tools: str | None = None
    position: str | None = None


class JobUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    company: str | None = None
    location: str | None = None
    required_skills: str | None = None
    required_tools: str | None = None
    position: str | None = None


class JobPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    company: str
    location: str
    required_skills: str | None
    required_tools: str | None
    position: str | None
    recruiter_id: int
    created_at: datetime
