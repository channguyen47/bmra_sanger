"""Versioned Sanger routes; the legacy /api aliases use the same handlers."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile

from bmra_bio.sequences import MAX_UPLOAD_BYTES
from bmra_sanger.schemas import AddFeatureRequest, AlignmentRequest, AlignmentResponse, SangerRecord
from bmra_sanger.services import SangerService

router = APIRouter()


def service_for(request: Request) -> SangerService:
    return request.app.state.sanger_service


@router.get("/health")
@router.get("/health/live")
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready")
def readiness(request: Request) -> dict[str, str]:
    storage = request.app.state.sanger_settings.projects_dir
    if not storage.exists() or not storage.is_dir():
        raise HTTPException(status_code=503, detail="Project storage is unavailable")
    return {"status": "ok"}


@router.get("/info")
def info() -> dict[str, str]:
    return {"application": "sanger", "version": "0.1.0", "api_version": "v1"}


@router.get("/records", response_model=list[SangerRecord])
def get_records(service: SangerService = Depends(service_for)) -> list[SangerRecord]:
    return service.list_records()


@router.get("/records/{project}/{entry_id}/{record_index}/trace")
def get_trace(project: str, entry_id: str, record_index: int, start_base: int = Query(ge=1), end_base: int = Query(ge=1), service: SangerService = Depends(service_for)) -> dict:
    try:
        return service.trace_window(project, entry_id, record_index, start_base, end_base)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/records/import", response_model=list[SangerRecord])
async def import_records(file: UploadFile = File(...), project: str = Form(...), name: str = Form(...), service: SangerService = Depends(service_for)) -> list[SangerRecord]:
    contents = await file.read(MAX_UPLOAD_BYTES + 1)
    try:
        return service.import_file(project, name, file.filename or "", contents)
    except FileExistsError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except (UnicodeError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.put("/records", response_model=SangerRecord)
def update_record(record: SangerRecord, service: SangerService = Depends(service_for)) -> SangerRecord:
    try:
        return service.save_record(record)
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/records/features", response_model=SangerRecord)
def create_feature(request: AddFeatureRequest, service: SangerService = Depends(service_for)) -> SangerRecord:
    try:
        return service.add_feature(request.record, request.feature)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/align", response_model=AlignmentResponse)
def align(request: AlignmentRequest, service: SangerService = Depends(service_for)) -> AlignmentResponse:
    try:
        return service.align(request.reference, request.queries)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
