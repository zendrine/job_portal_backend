"""Bridge from backend → AI microservice (resume filter / score / sort)."""

from typing import Any

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class AIClient:
    def __init__(self) -> None:
        self.base_url = get_settings().ai_service_url.rstrip("/")
        logger.debug("AIClient initialized base_url=%s", self.base_url)

    def score_candidates(self, job: dict[str, Any], candidates: list[dict[str, Any]]) -> dict[str, Any]:
        url = f"{self.base_url}/api/v1/score"
        logger.info("AI POST %s candidates=%s job_title=%s", url, len(candidates), job.get("title"))
        with httpx.Client(timeout=60.0) as client:
            response = client.post(
                url,
                json={"job": job, "candidates": candidates},
            )
            logger.debug("AI score response status=%s", response.status_code)
            response.raise_for_status()
            data = response.json()
            logger.info("AI score OK results=%s", len(data.get("results", [])))
            return data

    def filter_candidates(
        self,
        candidates: list[dict[str, Any]],
        skills: list[str] | None = None,
        tools: list[str] | None = None,
        min_score: float | None = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}/api/v1/filter"
        logger.info(
            "AI POST %s candidates=%s skills=%s tools=%s min_score=%s",
            url,
            len(candidates),
            skills,
            tools,
            min_score,
        )
        with httpx.Client(timeout=60.0) as client:
            response = client.post(
                url,
                json={
                    "candidates": candidates,
                    "skills": skills or [],
                    "tools": tools or [],
                    "min_score": min_score,
                },
            )
            logger.debug("AI filter response status=%s", response.status_code)
            response.raise_for_status()
            data = response.json()
            logger.info("AI filter OK count=%s", data.get("count"))
            return data

    def sort_candidates(
        self,
        candidates: list[dict[str, Any]],
        by: str = "score",
        descending: bool = True,
    ) -> dict[str, Any]:
        url = f"{self.base_url}/api/v1/sort"
        logger.info("AI POST %s candidates=%s by=%s desc=%s", url, len(candidates), by, descending)
        with httpx.Client(timeout=60.0) as client:
            response = client.post(
                url,
                json={"candidates": candidates, "by": by, "descending": descending},
            )
            logger.debug("AI sort response status=%s", response.status_code)
            response.raise_for_status()
            data = response.json()
            logger.info("AI sort OK count=%s", data.get("count"))
            return data


ai_client = AIClient()
