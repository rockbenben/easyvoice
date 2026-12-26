"""FastAPI application factory and HTTP error boundaries."""
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import __version__, config
from app.routes import general, speech, subtitles, voices
from app.routes.common import generation_error
from app.sessions import MissingProject, PageBusy, Sessions

DIST = config.ROOT / "frontend" / "dist"
log = logging.getLogger(__name__)


def create_app(on_exit=None):
    app = FastAPI(title="EasyVoice", version=__version__, docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
    app.state.sessions = Sessions()
    app.state.on_exit = on_exit

    @app.exception_handler(MissingProject)
    async def missing_project(request, exc):
        return JSONResponse({"detail": "err.no_project"}, status_code=409)

    @app.exception_handler(PageBusy)
    async def busy(request, exc):
        return JSONResponse({"detail": "btn.generating"}, status_code=409)

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        # Cross-origin forms cannot set this header. No CORS permissions.
        if request.method not in ("GET", "HEAD") and request.headers.get("x-easyvoice") != "1":
            return JSONResponse({"detail": "Forbidden"}, status_code=403)
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"detail": "err.invalid_input"}, status_code=422)

    @app.exception_handler(Exception)
    async def failed(request, exc):
        log.exception("EasyVoice request failed")
        return JSONResponse({"detail": generation_error(exc)}, status_code=500)

    for router in (general.router, voices.router, speech.router, subtitles.router):
        app.include_router(router)

    if (DIST / "index.html").is_file():
        app.mount("/", StaticFiles(directory=DIST, html=True))
    return app
