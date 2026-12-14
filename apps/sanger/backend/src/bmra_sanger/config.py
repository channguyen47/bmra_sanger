"""Sanger settings from the central framework configuration."""

import ipaddress
import os
from dataclasses import dataclass
from pathlib import Path

from bmra_core.config import read_flat_config

def _source_repo_root() -> Path | None:
    for candidate in Path(__file__).resolve().parents:
        if (candidate / "configs/framework.yaml").is_file():
            return candidate
    return None


SOURCE_REPO_ROOT = _source_repo_root()
REPO_ROOT = SOURCE_REPO_ROOT or Path.cwd()
DEFAULT_CONFIG = REPO_ROOT / "configs/framework.yaml"


@dataclass(frozen=True)
class SangerSettings:
    projects_dir: Path
    host: str
    port: int
    allowed_cidrs: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]
    cors_origins: tuple[str, ...]


def load_settings() -> SangerSettings:
    configured = os.getenv("BMRA_FRAMEWORK_CONFIG")
    if configured is None and SOURCE_REPO_ROOT is None:
        raise ValueError("BMRA_FRAMEWORK_CONFIG is required outside a source checkout")
    config_file = Path(configured) if configured is not None else DEFAULT_CONFIG
    values = read_flat_config(config_file)
    if values.get("sanger_id") != "sanger":
        raise ValueError("Framework config must define sanger_id: sanger")
    projects_path = Path(os.getenv("SANGER_PROJECTS_DIR", values["sanger_projects_dir"]))
    projects_path = projects_path if projects_path.is_absolute() else REPO_ROOT / projects_path
    host = os.getenv("SANGER_BIND_HOST", values["sanger_host"])
    ipaddress.ip_address(host)
    port = int(os.getenv("SANGER_PORT", values["sanger_port"]))
    if not 1 <= port <= 65535:
        raise ValueError("Sanger port must be between 1 and 65535")
    cidrs = os.getenv("SANGER_ALLOWED_CIDRS", values["sanger_allowed_cidrs"])
    allowed = tuple(ipaddress.ip_network(item.strip(), strict=False) for item in cidrs.split(",") if item.strip())
    if not allowed:
        raise ValueError("At least one allowed CIDR is required")
    cors = os.getenv("SANGER_CORS_ORIGINS", values.get("sanger_cors_origins", ""))
    origins = tuple(item.strip().rstrip("/") for item in cors.split(",") if item.strip())
    if "*" in origins:
        raise ValueError("Wildcard CORS origins are not allowed")
    return SangerSettings(projects_path, host, port, allowed, origins)


if __name__ == "__main__":
    import sys

    selected = load_settings()
    if len(sys.argv) != 2 or sys.argv[1] not in {"host", "port"}:
        raise SystemExit("Usage: python -m bmra_sanger.config host|port")
    print(getattr(selected, sys.argv[1]))
