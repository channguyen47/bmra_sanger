"""Inventory database connection from the central framework config."""

import os
from pathlib import Path

from bmra_core.config import read_flat_config


def database_dsn() -> str:
    override = os.getenv("BMRA_INVENTORY_DATABASE_URL")
    if override:
        return override
    configured = os.getenv("BMRA_FRAMEWORK_CONFIG")
    if configured:
        config = Path(configured)
    else:
        config = next(
            (parent / "configs/framework.yaml" for parent in Path(__file__).resolve().parents
             if (parent / "configs/framework.yaml").is_file()),
            None,
        )
    if config is None:
        raise ValueError("BMRA_FRAMEWORK_CONFIG is required outside a source checkout")
    values = read_flat_config(config)
    return (
        f"host={values['postgres_host']} port={values['postgres_port']} "
        f"user={values['postgres_user']} dbname={values['postgres_database']}"
    )
