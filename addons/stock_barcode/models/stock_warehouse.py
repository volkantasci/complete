# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class StockWarehouseBarcode(models.Model):
    _inherit = "stock.warehouse"

    def _get_picking_type_create_values(self, max_sequence):
        data, next_seq = super()._get_picking_type_create_values(max_sequence)
        if "out_type_id" in data:
            data["out_type_id"].setdefault("restrict_scan_source_location", "mandatory")
            data["out_type_id"].setdefault("restrict_scan_dest_location", "no")
            data["out_type_id"].setdefault("color", 10)
        if "pick_type_id" in data:
            data["pick_type_id"].setdefault("restrict_scan_source_location", "mandatory")
            data["pick_type_id"].setdefault("restrict_scan_dest_location", "no")
        if "in_type_id" in data:
            data["in_type_id"].setdefault("color", 4)
        if "int_type_id" in data:
            data["int_type_id"].setdefault("color", 3)
        return data, next_seq
