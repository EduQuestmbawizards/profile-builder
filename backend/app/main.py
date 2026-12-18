import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db import close_pool
from app.routers import admin, auth, consent, counsellor, students


def _configure_logging() -> None:
    """Configure the 'pb' logger hierarchy idempotently for uvicorn."""
    pb_logger = logging.getLogger("pb")
    pb_logger.setLevel(logging.INFO)
    pb_logger.propagate = False
    if not pb_logger.handlers:
        handler = logging.StreamHandler()
        handler.setLevel(logging.INFO)
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
        )
        pb_logger.addHandler(handler)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    close_pool()


def create_app() -> FastAPI:
    _configure_logging()
    settings = get_settings()
    app = FastAPI(
        title="AI Profile Builder API",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health_check() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(admin.router)
    app.include_router(auth.router)
    app.include_router(consent.router)
    app.include_router(counsellor.router)
    app.include_router(students.router)

    return app


app = create_app()
