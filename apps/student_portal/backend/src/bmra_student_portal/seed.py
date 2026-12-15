"""Validate or import the six synthetic project folders.

Dry-run needs no database. --apply uses the portal editor role and skips
existing slugs, so curator changes are never overwritten on a repeat run.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from .storage import FileStorage, validated

DEFAULT_ROOT = Path(__file__).resolve().parents[3] / "seed_data" / "projects"
ALLOWED_STATUSES = {"planned", "ongoing", "completed"}
ALLOWED_ROLES = {"student", "supervisor", "collaborator"}
ALLOWED_KINDS = {"document", "image", "graphic", "poster", "supplement"}


def local_file(folder: Path, relative: str) -> Path:
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute() or ".." in Path(relative).parts:
        raise ValueError(f"Unsafe seed path: {relative}")
    path = (folder / relative).resolve()
    if not path.is_relative_to(folder.resolve()) or not path.is_file():
        raise ValueError(f"Missing or unsafe seed file: {relative}")
    return path


def load_bundle(root: Path = DEFAULT_ROOT) -> list[dict]:
    folders = sorted(path for path in root.iterdir() if path.is_dir())
    if not folders:
        raise ValueError("No seed project folders found")
    projects = []
    slugs = set()
    for folder in folders:
        metadata = json.loads((folder / "project.json").read_text(encoding="utf-8"))
        slug = metadata["slug"]
        if slug != folder.name or slug in slugs or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
            raise ValueError(f"Invalid or duplicate slug: {slug}")
        slugs.add(slug)
        if metadata["research_status"] not in ALLOWED_STATUSES or metadata["publication_status"] != "published":
            raise ValueError(f"Invalid seed status: {slug}")
        if not metadata["title"].strip() or not metadata["abstract"].strip() or not metadata["members"] or not metadata["sections"]:
            raise ValueError(f"Incomplete seed project: {slug}")
        for member in metadata["members"]:
            if member["role"] not in ALLOWED_ROLES or not member["name"].strip():
                raise ValueError(f"Invalid member: {slug}")
        for section in metadata["sections"]:
            section["body_markdown"] = local_file(folder, section["path"]).read_text(encoding="utf-8")
        for asset in metadata["assets"]:
            if asset["kind"] not in ALLOWED_KINDS:
                raise ValueError(f"Invalid asset kind: {slug}")
            path = local_file(folder, asset["path"])
            data = path.read_bytes()
            validated(data, asset["media_type"])
            asset["data"] = data
            asset["filename"] = path.name
        for link in metadata.get("links", []):
            if not link["url"].startswith("https://"):
                raise ValueError(f"Invalid link: {slug}")
        projects.append(metadata)
    return projects


def apply(projects: list[dict], store: FileStorage | None = None) -> tuple[int, int]:
    import psycopg
    from psycopg.rows import dict_row

    from .config import dsn

    store = store or FileStorage()
    created = skipped = 0
    for project in projects:
        keys = []
        try:
            with psycopg.connect(dsn(False), row_factory=dict_row, connect_timeout=3) as db:
                row = db.execute(
                    "INSERT INTO student_portal.projects (title,slug,abstract,research_status,publication_status,start_date,end_date) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (slug) DO NOTHING RETURNING id",
                    (project["title"], project["slug"], project["abstract"], project["research_status"],
                     project["publication_status"], project["start_date"], project["end_date"])).fetchone()
                if row is None:
                    skipped += 1
                    continue
                project_id = row["id"]
                for member in project["members"]:
                    person = db.execute("SELECT id FROM student_portal.people WHERE name=%s AND affiliation=%s AND academic_title=%s ORDER BY id LIMIT 1",
                                        (member["name"], member["affiliation"], member["academic_title"])).fetchone()
                    person_id = person["id"] if person else db.execute(
                        "INSERT INTO student_portal.people (name,affiliation,academic_title) VALUES (%s,%s,%s) RETURNING id",
                        (member["name"], member["affiliation"], member["academic_title"])).fetchone()["id"]
                    db.execute("INSERT INTO student_portal.project_members (project_id,person_id,role,display_order) VALUES (%s,%s,%s,%s)",
                               (project_id, person_id, member["role"], member["display_order"]))
                for section in project["sections"]:
                    db.execute("INSERT INTO student_portal.project_sections (project_id,heading,body_markdown,display_order) VALUES (%s,%s,%s,%s)",
                               (project_id, section["heading"], section["body_markdown"], section["display_order"]))
                for asset in project["assets"]:
                    key, digest = store.put(asset["data"], asset["media_type"])
                    keys.append(key)
                    db.execute("INSERT INTO student_portal.project_assets "
                               "(project_id,label,kind,filename,storage_key,media_type,byte_size,sha256,publication_status) "
                               "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'published')",
                               (project_id, asset["label"], asset["kind"], asset["filename"], key,
                                asset["media_type"], len(asset["data"]), digest))
                for link in project.get("links", []):
                    db.execute("INSERT INTO student_portal.project_links (project_id,label,url,display_order) VALUES (%s,%s,%s,%s)",
                               (project_id, link["label"], link["url"], link["display_order"]))
            created += 1
        except BaseException:
            for key in keys:
                store.delete(key)
            raise
    return created, skipped


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--apply", action="store_true", help="Import into the configured PostgreSQL database")
    args = parser.parse_args()
    projects = load_bundle(args.root)
    for project in projects:
        print(f"{project['slug']}: {len(project['members'])} members, {len(project['sections'])} sections, {len(project['assets'])} assets")
    if args.apply:
        created, skipped = apply(projects)
        print(f"Seed complete: {created} created, {skipped} existing projects skipped")
    else:
        print(f"Validated {len(projects)} synthetic projects; no database changes (--apply to import)")


if __name__ == "__main__":
    main()
