from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import api_router
from app.core.config import get_settings
from app.core.logging import get_logger, setup_logging
from app.db.base import Base
from app.db.session import engine

# Ensure models are registered on Base.metadata
from app import models  # noqa: F401

setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Class 1: simple create_all. Later classes → Alembic migrations.
    logger.info("Backend startup — creating DB tables if missing")
    Base.metadata.create_all(bind=engine)
    logger.info("Backend ready")
    yield
    logger.info("Backend shutdown")


def create_app() -> FastAPI:
    settings = get_settings()
    logger.info("Creating FastAPI app name=%s env=%s", settings.app_name, settings.app_env)
    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router)
    logger.debug("API router mounted; CORS origins=%s", settings.cors_origin_list)

    @app.get("/health")
    def health() -> dict[str, str]:
        logger.debug("Health check OK")
        return {"status": "ok", "service": "backend"}

    return app


app = create_app()
