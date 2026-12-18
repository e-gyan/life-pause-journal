"""FastAPI application entrypoint for Life Pause Journal."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from app import ROOT_DIR, __version__
from app.config import get_settings
from app.database import close_db, init_db
from app.models import User
from app.routers import analytics, auth, journal, neon, studio
from app.routers.deps import get_current_user
from app.services.demo_seed import ensure_demo_account
from app.services.storage import get_user_media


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

    app.include_router(auth.router)
    app.include_router(studio.router)
    app.include_router(journal.router)
    app.include_router(analytics.router)
    app.include_router(neon.router)

    static_dir = ROOT_DIR / "static"
    static_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__, "app": settings.app_name}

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
