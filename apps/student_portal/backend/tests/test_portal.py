"""Storage safety and optional database-backed API integration."""
import os
from pathlib import Path

import pytest

from bmra_student_portal.storage import FileStorage, validated
from bmra_student_portal.seed import load_bundle


def test_file_storage_rejects_unsafe_content_and_keys(tmp_path):
    store = FileStorage(tmp_path)
    data = b"%PDF-1.4\nexample\n%%EOF"
    key, digest = store.put(data, "application/pdf")
    assert store.path(key).read_bytes() == data
    assert len(digest) == 64
    with pytest.raises(ValueError):
        store.path("../private.pdf")
    with pytest.raises(ValueError):
        validated(b"<html>unsafe</html>", "application/pdf")
    with pytest.raises(ValueError):
        validated(b"%PDF-" + b"x" * (10 * 1024 * 1024), "application/pdf")
    store.delete(key)
    assert not store.path(key).exists()


def test_synthetic_project_bundle_is_complete():
    projects = load_bundle()
    assert len(projects) == 6
    assert len({project["slug"] for project in projects}) == 6
    assert all(len(project["members"]) == 2 and len(project["sections"]) == 4 for project in projects)
    assert sum(len(project["assets"]) for project in projects) == 13
    assert all(project["publication_status"] == "published" for project in projects)


@pytest.mark.skipif(not (os.getenv("BMRA_PORTAL_TEST_ADMIN_DSN") and os.getenv("BMRA_PORTAL_TEST_PUBLIC_DSN")),
                    reason="Requires dedicated test PostgreSQL roles and migrated schema")
def test_public_role_only_sees_published_rows(tmp_path, monkeypatch):
    psycopg = pytest.importorskip("psycopg")
    from bmra_student_portal import main
    monkeypatch.setenv("BMRA_STUDENT_PORTAL_ADMIN_DATABASE_URL", os.environ["BMRA_PORTAL_TEST_ADMIN_DSN"])
    monkeypatch.setenv("BMRA_STUDENT_PORTAL_PUBLIC_DATABASE_URL", os.environ["BMRA_PORTAL_TEST_PUBLIC_DSN"])
    monkeypatch.setattr(main, "storage", FileStorage(tmp_path))
    slug = "portal-test-" + os.urandom(6).hex()
    project = main.create_project(main.Project(title="Portal test", slug=slug))
    try:
        assert all(row["slug"] != slug for row in main.public_projects(q="", research_status=None, limit=20, offset=0)["items"])
        with pytest.raises(main.HTTPException) as missing:
            main.public_project(slug)
        assert missing.value.status_code == 404
        with psycopg.connect(os.environ["BMRA_PORTAL_TEST_PUBLIC_DSN"]) as db:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                db.execute("SELECT * FROM student_portal.projects")
        with psycopg.connect(os.environ["BMRA_PORTAL_TEST_PUBLIC_DSN"]) as db:
            inventory = db.execute("SELECT 1 FROM information_schema.schemata WHERE schema_name='inventory'").fetchone()
        assert inventory is None
        main.publish_project(project["id"], main.Publication(published=True))
        assert main.public_project(slug)["title"] == "Portal test"
        document = b"%PDF-1.4\nexample\n%%EOF"
        key, digest = main.storage.put(document, "application/pdf")
        with main.connection() as db:
            asset = main.insert(db, "project_assets", {"project_id": project["id"], "label": "Example document",
                "kind": "document", "filename": "example.pdf", "storage_key": key,
                "media_type": "application/pdf", "byte_size": len(document), "sha256": digest})
        with pytest.raises(main.HTTPException):
            main.public_asset(asset["id"])
        main.publish_asset(asset["id"], main.Publication(published=True))
        assert main.public_asset(asset["id"]).path == main.storage.path(key)
        main.publish_project(project["id"], main.Publication(published=False))
        with pytest.raises(main.HTTPException):
            main.public_asset(asset["id"])
        with pytest.raises(main.HTTPException):
            main.public_project(slug)
    finally:
        main.delete_project(project["id"])
