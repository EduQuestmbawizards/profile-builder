import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings
from app.db import close_pool
from app.routers import admin, auth, cds, consent, counsellor, planner, students


def validate_startup_config(settings: Settings) -> None:
    """Fail closed on startup in non-dev modes if required keys or model names are missing."""
    is_dev = settings.app_env.strip().lower() == "development"
    is_replay = settings.dev_api_mode.strip().lower() == "replay"
    if is_dev or is_replay:
        return

    provider = settings.llm_provider.strip().lower()
    if provider == "openai":
        if not settings.openai_api_key.strip() or not settings.openai_model.strip():
            raise RuntimeError("Startup failed: OPENAI_API_KEY and OPENAI_MODEL are required in non-dev mode")
    elif provider == "gemini":
        if not settings.gemini_api_key.strip() or not settings.gemini_model.strip():
            raise RuntimeError("Startup failed: GEMINI_API_KEY and GEMINI_MODEL are required in non-dev mode")
    else:
        raise RuntimeError(f"Startup failed: unsupported LLM_PROVIDER '{settings.llm_provider}'")

    if not settings.tavily_api_key.strip() or not settings.firecrawl_api_key.strip():
        raise RuntimeError("Startup failed: TAVILY_API_KEY and FIRECRAWL_API_KEY are required in non-dev mode")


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
    validate_startup_config(settings)
    app = FastAPI(
        title="AI Profile Builder API",
        version="0.1.0",
        lifespan=lifespan,
    )

    cors_origins = settings.cors_origins_list
    if not cors_origins or "*" in cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origin_regex=".*",
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    else:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.get("/api/health")
    def health_check() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(admin.router)
    app.include_router(auth.router)
    app.include_router(cds.router)
    app.include_router(cds.admin_cds_router)
    app.include_router(consent.router)
    app.include_router(counsellor.router)
    app.include_router(planner.router)
    app.include_router(planner.admin_catalog_router)
    app.include_router(students.router)

    return app


app = create_app()
