from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings
from app.db.session import dispose_engine


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            dispose_engine()

    application = FastAPI(title="BizMind API", version="0.1.0", debug=False, lifespan=lifespan)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    application.include_router(api_router, prefix=settings.api_prefix)

    @application.get("/", tags=["health"])
    def root_status() -> dict[str, str]:
        return {
            "service": "BizMind API",
            "status": "ok",
            "docs": "/docs",
            "ready": f"{settings.api_prefix}/ready",
        }

    return application


app = create_app()
