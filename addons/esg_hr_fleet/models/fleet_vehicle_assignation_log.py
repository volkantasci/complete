# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class FleetVehicleAssignationLog(models.Model):
    _name = "fleet.vehicle.assignation.log"
    _inherit = ["fleet.vehicle.assignation.log"]

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        related="vehicle_id.company_id",
        store=True,
        index=True,
        readonly=True,
    )
