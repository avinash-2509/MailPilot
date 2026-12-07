import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.sessions import SessionMiddleware

from .config import get_settings
from .database import Base, engine
from .routes import api
from .services.scheduler import start_scheduler, stop_scheduler
from .services.workflows import runtime

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("mailpilot")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if settings.production_warnings: raise RuntimeError("; ".join(settings.production_warnings))
    async with engine.begin() as conn: await conn.run_sync(Base.metadata.create_all)
    try: await runtime.start()
    except Exception as exc:
        logger.warning("LangGraph persistence unavailable; approval workflows are disabled: %s", exc)
    if settings.enable_scheduler: start_scheduler(settings.email_sync_interval_minutes)
    yield
    stop_scheduler(); await runtime.stop(); await engine.dispose()


settings = get_settings()
app = FastAPI(title="MailPilot AI API", version="1.0.0", lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=settings.app_secret_key, session_cookie="mailpilot_session", same_site="lax", https_only=settings.session_cookie_secure, max_age=60 * 60 * 24 * 7)
app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_url], allow_credentials=True, allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type", "X-Requested-With"])
app.include_router(api)


@app.get("/health")
async def health(): return {"status": "ok", "service": "mailpilot-api"}


@app.exception_handler(RuntimeError)
async def runtime_error(_: Request, exc: RuntimeError): return JSONResponse(status_code=503, content={"detail": str(exc)})

