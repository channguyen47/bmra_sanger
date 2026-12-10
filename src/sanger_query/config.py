"""Server defaults, relative to the repository root."""

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_FILE = REPO_ROOT / "config" / "framework.yaml"


def settings() -> dict:
    values = {}
    for line in CONFIG_FILE.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition(":")
        if not separator or key not in {"projects_dir", "host", "port", "allowed_cidrs"}:
            raise ValueError(f"Invalid framework setting: {line}")
        values[key] = value.strip().strip('"\'')
    values["projects_dir"] = os.getenv("SANGER_PROJECTS_DIR", values.get("projects_dir", "data/projects"))
    values["host"] = os.getenv("SANGER_BIND_HOST", os.getenv("SANGER_LAN_IP", values.get("host", "127.0.0.1")))
    values["port"] = int(os.getenv("SANGER_PORT", values.get("port", 8000)))
    values["allowed_cidrs"] = os.getenv("SANGER_ALLOWED_CIDRS", values.get("allowed_cidrs", "127.0.0.0/8,::1/128"))
    return values


def projects_dir() -> Path:
    path = Path(settings()["projects_dir"])
    return path if path.is_absolute() else REPO_ROOT / path


if __name__ == "__main__":
    import sys

    print(settings()[sys.argv[1]])
