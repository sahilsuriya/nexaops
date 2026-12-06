import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.router import api
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import configure_logging, request_id_var
from app.core.middleware import RequestContextMiddleware
from app.db.session import init_db

log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    init_db()
    s = get_settings()
    if s.is_dev and s.seed_demo_on_startup:
        from app.seed import seed_demo

        seed_demo()
    log.info("started", extra={"fields": {"env": s.app_env, "llm_provider": s.llm_provider}})
    yield


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title=f"{s.app_name} API", version="0.1.0", lifespan=lifespan, docs_url="/docs" if s.is_dev else None, redoc_url=None)
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_list, allow_credentials=False, allow_methods=["*"], allow_headers=["*"], expose_headers=["x-request-id"])
    app.add_middleware(RequestContextMiddleware)

    def _err(status: int, code: str, message: str, details: dict | None = None) -> JSONResponse:
        return JSONResponse(status_code=status, content={"error": {"code": code, "message": message, "details": details or {}, "request_id": request_id_var.get()}})

    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        return _err(exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        fields = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
        return _err(422, "validation_error", "Some fields are invalid", {"fields": fields})

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception):
        log.exception("unhandled error")  # details stay in logs; the client gets a generic message
        return _err(500, "internal_error", "Something went wrong. Quote the request ID if you contact support.")

    app.include_router(api)
    return app


app = create_app()
