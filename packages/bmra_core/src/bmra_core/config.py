"""Read the existing flat framework configuration format without extra dependencies."""

from pathlib import Path


def read_flat_config(path: Path, allowed_keys: set[str]) -> dict[str, str]:
    values: dict[str, str] = {}
    for line_number, raw_line in enumerate(path.read_text().splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition(":")
        if not separator or key not in allowed_keys or key in values:
            raise ValueError(f"Invalid configuration at line {line_number}")
        values[key] = value.strip().strip("\"'")
    return values
