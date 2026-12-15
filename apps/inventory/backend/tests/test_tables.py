from unittest.mock import patch

import pytest

from bmra_inventory.api import tables as routes
from bmra_inventory.config import visible_columns


def test_visible_columns_are_ordered_and_validated(tmp_path, monkeypatch):
    config = tmp_path / "inventory.yaml"
    config.write_text('id: inventory\nvisible_columns_equipment: ["model", "equipment_name"]\n')
    monkeypatch.setenv("BMRA_INVENTORY_CONFIG", str(config))
    assert visible_columns("equipment", ["equipment_name", "model"]) == ["model", "equipment_name"]
    config.write_text('id: inventory\nvisible_columns_equipment: ["model", "unknown"]\n')
    with pytest.raises(ValueError, match="visible_columns_equipment"):
        visible_columns("equipment", ["equipment_name", "model"])


def test_batch_route_passes_full_row_data_to_store():
    full_data = {"equipment_name": "New", "metadata_note": "hidden value"}
    item = {"id": 7, "revision": 3, "data": full_data}
    with patch.object(routes.store, "update_many", return_value=[item]) as update:
        result = routes.update_rows("equipment", routes.BatchUpdate(rows=[item]))
    update.assert_called_once_with("equipment", [item])
    assert result["rows"][0]["data"] == full_data
