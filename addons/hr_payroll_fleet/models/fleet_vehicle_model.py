# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class FleetVehicleModel(models.Model):
    _inherit = "fleet.vehicle.model"

    can_be_requested = fields.Boolean(
        string="Can be requested",
        company_dependent=True,
        tracking=True,
        default=False,
        help=
            "Whether vehicles of this model can be requested by employees for personal use.",
    )
    default_car_value = fields.Float(
        string="Catalog Value (VAT Incl.)",
        tracking=True,
        default=0.0,
        help=
            "Catalog value including VAT used to estimate the employer cost of the vehicle.",
    )
