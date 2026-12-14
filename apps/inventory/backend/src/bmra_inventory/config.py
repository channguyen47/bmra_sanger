"""Inventory database connection from its app config."""

import os
from pathlib import Path

from bmra_core.config import read_flat_config


def database_dsn() -> str:
    override = os.getenv("BMRA_INVENTORY_DATABASE_URL")
    if override:
        return override
    configured = os.getenv("BMRA_INVENTORY_CONFIG")
    if configured:
        config = Path(configured)
    else:
        config = next(
            (parent / "configs/apps/inventory.yaml" for parent in Path(__file__).resolve().parents
             if (parent / "configs/apps/inventory.yaml").is_file()),
            None,
        )
    if config is None:
        raise ValueError("BMRA_INVENTORY_CONFIG is required outside a source checkout")
    values = read_flat_config(config)
    if values.get("id") != "inventory":
        raise ValueError("Inventory config must define id: inventory")
    return (
        f"host={values['postgres_host']} port={values['postgres_port']} "
        f"user={values['postgres_user']} dbname={values['postgres_database']}"
    )
