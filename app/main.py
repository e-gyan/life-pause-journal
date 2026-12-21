"""FastAPI application entrypoint for Life Pause Journal."""

from __future__ import annotations

from contextlib import asynccontextmanager
import logging
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import ROOT_DIR, __version__
from app.config import get_settings
from app.database import close_db, init_db
from app.models import User
from app.routers import analytics, auth, journal, neon, studio
from app.routers.deps import get_current_user
from app.security import redact_pii
from app.services.demo_seed import ensure_demo_account
from app.services.storage import get_user_media

logger = logging.getLogger("life_pause_journal")


def _build_connect_src() -> str:
    settings = get_settings()
    sources = ["'self'"]
    for raw_url in [settings.neon_realtime_url, settings.neon_auth_base_url]:
        val = raw_url.strip()
        if not val:
            continue
        parsed = urlsplit(val)
        if parsed.scheme and parsed.netloc:
            sources.append(f"{parsed.scheme}://{parsed.netloc}")
            if parsed.scheme == "https":
                sources.append(f"wss://{parsed.netloc}")
    return " ".join(dict.fromkeys(sources))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await init_db()
    await ensure_demo_account()
    yield
    await close_db()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description="Multi-user personal life and business intelligence journaling PWA.",
        lifespan=lifespan,
    )

    app.add_middleware(GZipMiddleware, minimum_size=500)

    @app.middleware("http")
    async def security_headers(request: Request, call_next) -> Response:
        response = await call_next(request)
        connect_src = _build_connect_src()
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), geolocation=(), microphone=(self)"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "img-src 'self' data: blob: https:; "
            "media-src 'self' blob:; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com data:; "
            "script-src 'self'; "
            f"connect-src {connect_src};"
        )
        return response

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s: %s", request.method, request.url.path, redact_pii(str(exc)))
        if isinstance(exc, RuntimeError) and "Production mode requires" in str(exc):
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"detail": str(exc)},
            )
        if isinstance(exc, ValueError) and ("Fernet key" in str(exc) or "decrypt" in str(exc).lower()):
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"detail": "Encryption configuration error: verify ENCRYPTION_KEYS is a valid Fernet key."},
            )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error. Check server logs and /api/health for configuration diagnostics."},
        )

    app.include_router(auth.router)
    app.include_router(studio.router)
    app.include_router(journal.router)
    app.include_router(analytics.router)
    app.include_router(neon.router)

    static_dir = ROOT_DIR / "static"
    static_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @app.get("/api/health")
    async def health() -> dict:
        live_settings = get_settings()
        missing = live_settings.missing_production_secrets()
        return {
            "status": "ok" if not missing else "degraded",
            "version": __version__,
            "app": live_settings.app_name,
            "env": live_settings.app_env,
            "database_backend": "postgresql" if live_settings.is_postgres() else "sqlite",
            "config_ok": len(missing) == 0,
            "secrets_source": live_settings.secrets_source_label(),
            "missing_secrets": missing,
        }

    @app.get("/api/media/{filename}")
    async def serve_private_media(
        filename: str,
        user: User = Depends(get_current_user),
    ) -> Response:
        safe_name = Path(filename).name
        loaded = await get_user_media(user.id, safe_name)
        if loaded is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found.")
        content, media_type = loaded
        return Response(
            content=content,
            media_type=media_type,
            headers={"Cache-Control": "private, max-age=300"},
        )

    @app.get("/manifest.webmanifest")
    async def pwa_manifest() -> FileResponse:
        return FileResponse(
            path=str(static_dir / "manifest.webmanifest"),
            media_type="application/manifest+json",
        )

    @app.get("/sw.js")
    async def service_worker() -> FileResponse:
        return FileResponse(
            path=str(static_dir / "sw.js"),
            media_type="application/javascript",
        )

    @app.get("/", response_class=HTMLResponse)
    async def index() -> HTMLResponse:
        html_path = ROOT_DIR / "templates" / "index.html"
        return HTMLResponse(content=html_path.read_text(encoding="utf-8"))

    return app


app = create_app()
