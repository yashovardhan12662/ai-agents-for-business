from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import auth as auth_router
from app.api.v1 import dashboard as dashboard_router
from app.api.v1 import operations as operations_router
from app.api.ws import router as ws_router
from app.core.config import get_settings
from app.core.exceptions import ResqGridError
from app.core.logging import configure_logging
from app.core.rate_limit import RateLimitMiddleware
from app.database.session import init_db, session_scope
from app.mcp.server import create_resqgrid_mcp_server
from app.services.simulation_service import initialize_demo_data

configure_logging()


def create_app() -> FastAPI:
    settings = get_settings()
    http_mcp = create_resqgrid_mcp_server(enable_http_auth=False)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        await init_db()
        if settings.ENABLE_HYDERABAD_DEMO_SEED:
            async with session_scope() as db:
                await initialize_demo_data(db)
        async with http_mcp.session_manager.run():
            yield

    application = FastAPI(
        title="RESQGRID AI",
        description="AI-Powered Emergency Response & Intelligent Supply Chain Coordination Platform",
        version="1.0.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=r"https://.*\.vercel\.app",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.add_middleware(RateLimitMiddleware, max_requests_per_minute=settings.RATE_LIMIT_REQUESTS_PER_MINUTE)

    @application.exception_handler(ResqGridError)
    async def resqgrid_error_handler(_request: Request, exc: ResqGridError):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message, "code": exc.code})

    @application.get("/health")
    async def health_check():
        return {
            "status": "ok",
            "service": settings.APP_NAME,
            "mcp_server": "RESQGRID MCP SERVER",
            "environment": settings.APP_ENV,
        }

    application.include_router(auth_router.router, prefix="/api/v1")
    application.include_router(dashboard_router.router, prefix="/api/v1")
    application.include_router(operations_router.router, prefix="/api/v1")
    application.include_router(ws_router)

    # Mount official MCP 2.x Streamable HTTP transport at /mcp
    application.mount("/mcp", http_mcp.streamable_http_app(streamable_http_path="/"))
    return application


app = create_app()
