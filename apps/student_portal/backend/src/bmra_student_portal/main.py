"""Versioned public exhibition and authenticated curator API."""
from __future__ import annotations

import hmac
import re
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal

import psycopg
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from psycopg import sql
from psycopg.rows import dict_row

from .config import admin_secret, dsn, settings
from .storage import FileStorage, MAX_BYTES

PREFIX = "/api/student_portal/v1"
app = FastAPI(title="BMRA Student Project Portal", version="0.1.0",
              docs_url=PREFIX + "/docs", openapi_url=PREFIX + "/openapi.json")
try:
    origins = [x.strip() for x in settings().get("cors_origins", "").split(",") if x.strip()]
except ValueError:
    origins = []
if origins:
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET"], allow_headers=["Content-Type"])
storage = FileStorage()


@contextmanager
def connection(public: bool = False):
    try:
        with psycopg.connect(dsn(public), row_factory=dict_row, connect_timeout=3) as db:
            yield db
    except psycopg.Error as error:
        raise HTTPException(503, "Portal database unavailable") from error


def auth(authorization: str | None = Header(default=None)):
    try:
        secret = admin_secret()
    except (OSError, ValueError) as error:
        raise HTTPException(503, "Administrator authentication unavailable") from error
    if not authorization or not authorization.startswith("Bearer ") or not hmac.compare_digest(authorization[7:], secret):
        raise HTTPException(401, "Administrator token required", headers={"WWW-Authenticate": "Bearer"})


def one(db, statement, args=()):
    row = db.execute(statement, args).fetchone()
    if row is None:
        raise HTTPException(404, "Resource not found")
    return row


class Project(BaseModel):
    title: str = Field(min_length=1, max_length=250)
    slug: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=250)
    abstract: str = Field(default="", max_length=20000)
    research_status: Literal["planned", "ongoing", "completed"] = "ongoing"
    start_date: date | None = None
    end_date: date | None = None


class ProjectPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=250)
    slug: str | None = Field(default=None, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=250)
    abstract: str | None = Field(default=None, max_length=20000)
    research_status: Literal["planned", "ongoing", "completed"] | None = None
    start_date: date | None = None
    end_date: date | None = None


class Publication(BaseModel):
    published: bool


class Person(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    affiliation: str = Field(default="", max_length=250)
    academic_title: str = Field(default="", max_length=100)


class Member(BaseModel):
    person_id: int = Field(gt=0)
    role: Literal["student", "supervisor", "collaborator"]
    display_order: int = Field(default=0, ge=0)


class Section(BaseModel):
    heading: str = Field(min_length=1, max_length=150)
    body_markdown: str = Field(default="", max_length=50000)
    display_order: int = Field(default=0, ge=0)


class Link(BaseModel):
    label: str = Field(min_length=1, max_length=200)
    url: str = Field(pattern=r"^https://[^\s]+$", max_length=2000)
    display_order: int = Field(default=0, ge=0)


def insert(db, table: str, values: dict):
    fields = list(values)
    statement = sql.SQL("INSERT INTO student_portal.{} ({}) VALUES ({}) RETURNING *").format(
        sql.Identifier(table), sql.SQL(",").join(map(sql.Identifier, fields)),
        sql.SQL(",").join(sql.Placeholder() for _ in fields))
    try:
        return one(db, statement, tuple(values.values()))
    except psycopg.errors.UniqueViolation as error:
        raise HTTPException(409, "Duplicate value") from error
    except (psycopg.errors.ForeignKeyViolation, psycopg.errors.CheckViolation, psycopg.errors.NotNullViolation) as error:
        raise HTTPException(422, "Invalid related record or value") from error


def update(db, table: str, where: str, keys: tuple, values: dict):
    if not values:
        raise HTTPException(422, "No fields supplied")
    fields = list(values)
    assignments = sql.SQL(",").join(sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder()) for k in fields)
    statement = sql.SQL("UPDATE student_portal.{} SET {} WHERE " + where + " RETURNING *").format(sql.Identifier(table), assignments)
    try:
        return one(db, statement, (*values.values(), *keys))
    except psycopg.errors.UniqueViolation as error:
        raise HTTPException(409, "Duplicate value") from error
    except (psycopg.errors.ForeignKeyViolation, psycopg.errors.CheckViolation, psycopg.errors.NotNullViolation) as error:
        raise HTTPException(422, "Invalid related record or value") from error


def details(db, project_id: int, public: bool):
    prefix = "published_" if public else ""
    project = one(db, f"SELECT * FROM student_portal.{prefix}projects WHERE id=%s", (project_id,))
    project["members"] = db.execute(
        f"SELECT * FROM student_portal.{prefix}members WHERE project_id=%s ORDER BY display_order,person_id", (project_id,)).fetchall() if public else db.execute(
        "SELECT m.*,p.name,p.affiliation,p.academic_title FROM student_portal.project_members m JOIN student_portal.people p ON p.id=m.person_id WHERE m.project_id=%s ORDER BY m.display_order,m.person_id", (project_id,)).fetchall()
    for name in ("sections", "assets", "links"):
        table = f"student_portal.{prefix}{name}" if public else f"student_portal.project_{name}"
        order = "display_order,id" if name != "assets" else "id"
        columns = "id,project_id,label,kind,filename,media_type,byte_size,sha256,created_at" if public and name == "assets" else "*"
        project[name] = db.execute(f"SELECT {columns} FROM {table} WHERE project_id=%s ORDER BY {order}", (project_id,)).fetchall()
    return project


@app.get(PREFIX + "/health/live")
def live():
    return {"status": "ok"}


@app.get(PREFIX + "/health/ready")
def ready():
    with connection(True) as db:
        db.execute("SELECT 1 FROM student_portal.published_projects LIMIT 0")
    with connection(False) as db:
        db.execute("SELECT 1 FROM student_portal.projects LIMIT 0")
    return {"status": "ok"}


@app.get(PREFIX + "/projects")
def public_projects(q: str = Query(default="", max_length=100),
                    research_status: Literal["planned", "ongoing", "completed"] | None = None,
                    limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0)):
    with connection(True) as db:
        condition = "(%s = '' OR title ILIKE '%%' || %s || '%%' OR abstract ILIKE '%%' || %s || '%%')"
        args = (q, q, q)
        if research_status:
            condition += " AND research_status=%s"
            args += (research_status,)
        total = db.execute(f"SELECT count(*) AS n FROM student_portal.published_projects WHERE {condition}", args).fetchone()["n"]
        rows = db.execute(f"SELECT * FROM student_portal.published_projects WHERE {condition} ORDER BY updated_at DESC,id DESC LIMIT %s OFFSET %s", (*args, limit, offset)).fetchall()
        return {"items": rows, "total": total, "limit": limit, "offset": offset}


@app.get(PREFIX + "/projects/{slug}")
def public_project(slug: str):
    with connection(True) as db:
        row = one(db, "SELECT id FROM student_portal.published_projects WHERE slug=%s", (slug,))
        return details(db, row["id"], True)


def asset_response(asset_id: int, download: bool, public: bool):
    table = "published_assets" if public else "project_assets"
    with connection(public) as db:
        asset = one(db, f"SELECT * FROM student_portal.{table} WHERE id=%s", (asset_id,))
    try:
        path = storage.path(asset["storage_key"])
    except ValueError as error:
        raise HTTPException(404, "File not found") from error
    if not path.is_file():
        raise HTTPException(404, "File not found")
    inline = asset["media_type"] in ("application/pdf", "image/png", "image/jpeg", "image/webp") and not download
    return FileResponse(path, media_type=asset["media_type"], filename=asset["filename"],
                        content_disposition_type="inline" if inline else "attachment",
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})


@app.get(PREFIX + "/assets/{asset_id}/file")
def public_asset(asset_id: int, download: bool = False):
    return asset_response(asset_id, download, True)


@app.get(PREFIX + "/admin/projects", dependencies=[Depends(auth)])
def admin_projects(limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0)):
    with connection() as db:
        rows = db.execute("SELECT * FROM student_portal.projects ORDER BY updated_at DESC,id DESC LIMIT %s OFFSET %s", (limit, offset)).fetchall()
        total = db.execute("SELECT count(*) AS n FROM student_portal.projects").fetchone()["n"]
        return {"items": rows, "total": total}


@app.post(PREFIX + "/admin/projects", status_code=201, dependencies=[Depends(auth)])
def create_project(item: Project):
    with connection() as db:
        return insert(db, "projects", item.model_dump())


@app.get(PREFIX + "/admin/projects/{project_id}", dependencies=[Depends(auth)])
def admin_project(project_id: int):
    with connection() as db:
        return details(db, project_id, False)


@app.patch(PREFIX + "/admin/projects/{project_id}", dependencies=[Depends(auth)])
def edit_project(project_id: int, item: ProjectPatch):
    values = item.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(422, "No fields supplied")
    if any(values.get(key) is None for key in ("title", "slug", "abstract", "research_status") if key in values):
        raise HTTPException(422, "Required fields cannot be null")
    values["updated_at"] = datetime.now(timezone.utc)
    with connection() as db:
        return update(db, "projects", "id=%s", (project_id,), values)


@app.delete(PREFIX + "/admin/projects/{project_id}", status_code=204, dependencies=[Depends(auth)])
def delete_project(project_id: int):
    with connection() as db:
        keys = [r["storage_key"] for r in db.execute("SELECT storage_key FROM student_portal.project_assets WHERE project_id=%s", (project_id,))]
        one(db, "DELETE FROM student_portal.projects WHERE id=%s RETURNING id", (project_id,))
    for key in keys:
        storage.delete(key)


@app.put(PREFIX + "/admin/projects/{project_id}/publication", dependencies=[Depends(auth)])
def publish_project(project_id: int, state: Publication):
    with connection() as db:
        return update(db, "projects", "id=%s", (project_id,), {"publication_status": "published" if state.published else "draft"})


@app.get(PREFIX + "/admin/people", dependencies=[Depends(auth)])
def people():
    with connection() as db:
        return db.execute("SELECT * FROM student_portal.people ORDER BY name,id LIMIT 500").fetchall()


@app.post(PREFIX + "/admin/people", status_code=201, dependencies=[Depends(auth)])
def create_person(item: Person):
    with connection() as db:
        return insert(db, "people", item.model_dump())


@app.put(PREFIX + "/admin/people/{person_id}", dependencies=[Depends(auth)])
def edit_person(person_id: int, item: Person):
    with connection() as db:
        return update(db, "people", "id=%s", (person_id,), item.model_dump())


@app.delete(PREFIX + "/admin/people/{person_id}", status_code=204, dependencies=[Depends(auth)])
def delete_person(person_id: int):
    with connection() as db:
        try:
            one(db, "DELETE FROM student_portal.people WHERE id=%s RETURNING id", (person_id,))
        except psycopg.errors.ForeignKeyViolation as error:
            raise HTTPException(409, "Person is still assigned to a project") from error


@app.post(PREFIX + "/admin/projects/{project_id}/members", status_code=201, dependencies=[Depends(auth)])
def add_member(project_id: int, item: Member):
    with connection() as db:
        return insert(db, "project_members", {"project_id": project_id, **item.model_dump()})


@app.delete(PREFIX + "/admin/projects/{project_id}/members/{person_id}/{role}", status_code=204, dependencies=[Depends(auth)])
def remove_member(project_id: int, person_id: int, role: str):
    with connection() as db:
        one(db, "DELETE FROM student_portal.project_members WHERE project_id=%s AND person_id=%s AND role=%s RETURNING project_id", (project_id, person_id, role))


@app.post(PREFIX + "/admin/projects/{project_id}/sections", status_code=201, dependencies=[Depends(auth)])
def add_section(project_id: int, item: Section):
    with connection() as db:
        return insert(db, "project_sections", {"project_id": project_id, **item.model_dump()})


@app.put(PREFIX + "/admin/projects/{project_id}/sections/{section_id}", dependencies=[Depends(auth)])
def edit_section(project_id: int, section_id: int, item: Section):
    with connection() as db:
        return update(db, "project_sections", "project_id=%s AND id=%s", (project_id, section_id), item.model_dump())


@app.delete(PREFIX + "/admin/projects/{project_id}/sections/{section_id}", status_code=204, dependencies=[Depends(auth)])
def remove_section(project_id: int, section_id: int):
    with connection() as db:
        one(db, "DELETE FROM student_portal.project_sections WHERE project_id=%s AND id=%s RETURNING id", (project_id, section_id))


@app.post(PREFIX + "/admin/projects/{project_id}/links", status_code=201, dependencies=[Depends(auth)])
def add_link(project_id: int, item: Link):
    with connection() as db:
        return insert(db, "project_links", {"project_id": project_id, **item.model_dump()})


@app.put(PREFIX + "/admin/projects/{project_id}/links/{link_id}", dependencies=[Depends(auth)])
def edit_link(project_id: int, link_id: int, item: Link):
    with connection() as db:
        return update(db, "project_links", "project_id=%s AND id=%s", (project_id, link_id), item.model_dump())


@app.delete(PREFIX + "/admin/projects/{project_id}/links/{link_id}", status_code=204, dependencies=[Depends(auth)])
def remove_link(project_id: int, link_id: int):
    with connection() as db:
        one(db, "DELETE FROM student_portal.project_links WHERE project_id=%s AND id=%s RETURNING id", (project_id, link_id))


@app.post(PREFIX + "/admin/projects/{project_id}/assets", status_code=201, dependencies=[Depends(auth)])
async def upload_asset(project_id: int, file: UploadFile = File(...),
                       label: str = Form(..., min_length=1, max_length=200),
                       kind: Literal["document", "image", "graphic", "poster", "supplement"] = Form(...)):
    media_type = file.content_type or ""
    data = await file.read(MAX_BYTES + 1)
    filename = Path(file.filename or "file").name
    if not re.fullmatch(r"[\w .()\-]{1,200}", filename, re.UNICODE) or filename in (".", ".."):
        raise HTTPException(422, "Invalid filename")
    expected = {"application/pdf": (".pdf",), "image/png": (".png",), "image/jpeg": (".jpg", ".jpeg"),
                "image/webp": (".webp",),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (".docx",)}
    if media_type == "application/octet-stream":
        media_type = next((kind for kind, suffixes in expected.items() if Path(filename).suffix.lower() in suffixes), "")
    if Path(filename).suffix.lower() not in expected.get(media_type, ()):
        raise HTTPException(422, "Filename extension does not match file type")
    try:
        key, digest = storage.put(data, media_type)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    try:
        with connection() as db:
            return insert(db, "project_assets", {"project_id": project_id, "label": label, "kind": kind,
                                                  "filename": filename, "storage_key": key,
                                                  "media_type": media_type, "byte_size": len(data), "sha256": digest})
    except BaseException:
        storage.delete(key)
        raise


@app.put(PREFIX + "/admin/assets/{asset_id}/publication", dependencies=[Depends(auth)])
def publish_asset(asset_id: int, state: Publication):
    with connection() as db:
        return update(db, "project_assets", "id=%s", (asset_id,), {"publication_status": "published" if state.published else "draft"})


@app.get(PREFIX + "/admin/assets/{asset_id}/file", dependencies=[Depends(auth)])
def admin_asset(asset_id: int, download: bool = False):
    return asset_response(asset_id, download, False)


@app.delete(PREFIX + "/admin/assets/{asset_id}", status_code=204, dependencies=[Depends(auth)])
def remove_asset(asset_id: int):
    with connection() as db:
        key = one(db, "DELETE FROM student_portal.project_assets WHERE id=%s RETURNING storage_key", (asset_id,))["storage_key"]
    storage.delete(key)
