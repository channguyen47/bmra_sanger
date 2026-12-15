"""App-owned settings. Secrets are service-owned files outside Git."""
import os
from pathlib import Path

from bmra_core.config import read_flat_config


def settings() -> dict[str, str]:
    path = os.getenv("BMRA_STUDENT_PORTAL_CONFIG")
    if not path:
        path = next((str(parent / "configs/apps/student_portal.yaml") for parent in Path(__file__).resolve().parents
                     if (parent / "configs/apps/student_portal.yaml").is_file()), None)
    if not path:
        raise ValueError("BMRA_STUDENT_PORTAL_CONFIG is required")
    values = read_flat_config(Path(path))
    if values.get("id") != "student_portal":
        raise ValueError("Invalid student portal config")
    return values


def dsn(public: bool) -> str:
    override = os.getenv("BMRA_STUDENT_PORTAL_PUBLIC_DATABASE_URL" if public else "BMRA_STUDENT_PORTAL_ADMIN_DATABASE_URL")
    if override:
        return override
    values = settings()
    user = values["postgres_public_user" if public else "postgres_admin_user"]
    return (f"host={values['postgres_host']} port={values['postgres_port']} "
            f"dbname={values['postgres_database']} user={user}")


def asset_root() -> Path:
    return Path(os.getenv("BMRA_STUDENT_PORTAL_ASSET_DIR", settings()["asset_dir"]))


def admin_secret() -> str:
    path = Path(os.getenv("BMRA_STUDENT_PORTAL_ADMIN_TOKEN_FILE", settings()["admin_token_file"]))
    token = path.read_text().strip()
    if len(token) < 32:
        raise ValueError("Admin token must contain at least 32 characters")
    return token
