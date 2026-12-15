# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models

USER_RELATION = "planning_vehicle_warehouse_user_rel"


class VehicleResUsers(models.Model):
    _inherit = "res.users"

    vehicle_warehouse_ids = fields.Many2many(  # mapped vehicles
        "planning.vehicle.warehouse",
        relation=USER_RELATION,
        column1="user_id",
        column2="vehicle_warehouse_id",
        string="Vehicle Warehouses",
    )
