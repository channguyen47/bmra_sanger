"""FastAPI composition root; static frontend hosting is optional."""

import ipaddress
import os
import tempfile
import importlib.util
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from bmra_sanger.api import router
from bmra_sanger.config import REPO_ROOT, SangerSettings, load_settings
from bmra_sanger.repositories import FileSystemRepository
from bmra_sanger.services import SangerService

API_PREFIX = "/api/sanger/v1"


def client_allowed(host: str, networks) -> bool:
    try:
        client_ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return any(client_ip in network for network in networks)


def create_app(settings: SangerSettings | None = None) -> FastAPI:
    settings = settings or load_settings()
    application = FastAPI(
        title="BMRA Sanger API",
        version="0.1.0",
        docs_url=f"{API_PREFIX}/docs",
        openapi_url=f"{API_PREFIX}/openapi.json",
    )
    application.state.sanger_settings = settings
    application.state.sanger_service = SangerService(FileSystemRepository(settings.projects_dir))

    if settings.cors_origins:
        application.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["GET", "POST", "PUT"], allow_headers=["Content-Type"], allow_credentials=False)

    @application.middleware("http")
    async def intranet_only(request: Request, call_next):
        host = request.client.host if request.client else ""
        if not client_allowed(host, settings.allowed_cidrs):
            return JSONResponse(status_code=403, content={"error": {"code": "forbidden", "message": "Forbidden"}})
        return await call_next(request)

    @application.exception_handler(StarletteHTTPException)
    async def http_error(_request: Request, error: StarletteHTTPException):
        code = "not_found" if error.status_code == 404 else "request_error"
        return JSONResponse(status_code=error.status_code, content={"error": {"code": code, "message": str(error.detail)}})

    @application.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, error: RequestValidationError):
        details = [{"field": ".".join(str(part) for part in item["loc"]), "message": item["msg"]} for item in error.errors()]
        return JSONResponse(status_code=422, content={"error": {"code": "validation_error", "message": "Request validation failed", "details": details}})

    application.include_router(router, prefix=API_PREFIX)
    application.include_router(router, prefix="/api", include_in_schema=False)

    @application.get("/docs", include_in_schema=False)
    def legacy_docs():
        return RedirectResponse(f"{API_PREFIX}/docs")

    if settings.serve_frontend:
        selected = os.getenv("SANGER_FRONTEND_DIR")
        if selected:
            frontend_dir = Path(selected)
        elif (REPO_ROOT / "deploy/linux/configure.py").is_file():
            temporary = tempfile.TemporaryDirectory(prefix="bmra-hub-")
            application.state.frontend_temporary = temporary
            script = REPO_ROOT / "deploy/linux/configure.py"
            spec = importlib.util.spec_from_file_location("bmra_frontend_builder", script)
            builder = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(builder)
            frontend_dir = Path(temporary.name) / "site"
            builder.build(frontend_dir)
        else:
            raise ValueError("SANGER_FRONTEND_DIR is required outside a source checkout")
        application.mount("/", StaticFiles(directory=frontend_dir, html=True), name="hub-frontend")

    return application


app = create_app()
