"""Inventory database connection from its app config."""

import os
import json
from pathlib import Path

from bmra_core.config import read_flat_config


def config_path() -> Path:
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
    return config


def app_config() -> dict[str, str]:
    config = config_path()
    values = read_flat_config(config)
    if values.get("id") != "inventory":
        raise ValueError("Inventory config must define id: inventory")
    return values


def visible_columns(table: str, allowed_fields: list[str]) -> list[str]:
    key = "visible_columns_" + table.replace("-", "_")
    try:
        columns = json.loads(app_config()[key])
    except (KeyError, json.JSONDecodeError) as error:
        raise ValueError(f"Invalid {key} in inventory config") from error
    if (not isinstance(columns, list) or not columns
            or any(not isinstance(column, str) or column not in allowed_fields for column in columns)
            or len(columns) != len(set(columns))):
        raise ValueError(f"Invalid {key} in inventory config")
    return columns


def frontend_max_cell_length() -> int:
    try:
        value = int(app_config()["frontend_max_cell_length"])
    except (KeyError, ValueError) as error:
        raise ValueError("Invalid frontend_max_cell_length in inventory config") from error
    if not 1 <= value <= 10000:
        raise ValueError("Invalid frontend_max_cell_length in inventory config")
    return value


def database_dsn() -> str:
    override = os.getenv("BMRA_INVENTORY_DATABASE_URL")
    if override:
        return override
    values = app_config()
    return (
        f"host={values['postgres_host']} port={values['postgres_port']} "
        f"user={values['postgres_user']} dbname={values['postgres_database']}"
    )
