# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class VehicleStockWarehouse(models.Model):
    _inherit = "stock.warehouse"

    vehicle_mapping_ids = fields.One2many(  # vehicle mappings
        "planning.vehicle.warehouse",
        "warehouse_id",
        string="Vehicle Mappings",
    )
