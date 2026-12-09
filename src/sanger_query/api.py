"""Stateless API and browser frontend for sequence editing and comparison."""

import ipaddress
import os
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from .alignment import align_to_reference
from .editor import add_feature
from .models import AddFeatureRequest, AlignmentRequest, AlignmentResult, SequenceRecord
from .sequence_io import MAX_UPLOAD_BYTES, parse_upload


app = FastAPI(title="Sanger Query", version="0.1.0")
WEB_DIR = Path(__file__).parent / "web"
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


def _allowed_networks() -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    configured = os.getenv("SANGER_ALLOWED_CIDRS", "127.0.0.0/8,::1/128")
    return tuple(ipaddress.ip_network(value.strip(), strict=False) for value in configured.split(",") if value.strip())


@app.middleware("http")
async def intranet_only(request: Request, call_next):
    try:
        client_ip = ipaddress.ip_address(request.client.host if request.client else "")
    except ValueError:
        return PlainTextResponse("Forbidden", status_code=403)
    if not any(client_ip in network for network in _allowed_networks()):
        return PlainTextResponse("Forbidden", status_code=403)
    return await call_next(request)


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/records/import", response_model=list[SequenceRecord])
async def import_records(file: UploadFile = File(...)) -> list[SequenceRecord]:
    contents = file.file.read(MAX_UPLOAD_BYTES + 1)
    try:
        return parse_upload(file.filename or "", contents)
    except (UnicodeError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.post("/api/records/features", response_model=SequenceRecord)
def create_feature(request: AddFeatureRequest) -> SequenceRecord:
    try:
        return add_feature(request.record, request.feature)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.post("/api/align", response_model=AlignmentResult)
def align(request: AlignmentRequest) -> AlignmentResult:
    return align_to_reference(request.reference, request.queries)
