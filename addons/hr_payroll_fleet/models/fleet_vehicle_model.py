# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields as odoo_fields
from odoo import models as odoo_models


class FleetModelPayrollExtension(odoo_models.Model):
    _inherit = "fleet.vehicle.model"

    can_be_requested = odoo_fields.Boolean(
        string='Can be requested',
        company_dependent=True,
        tracking=True,
        default=False,
        help='Whether vehicles of this model can be requested by employees for personal use.',
    )
    default_car_value = odoo_fields.Float(
        string='Catalog Value (VAT Incl.)',
        tracking=True,
        default=0.0,
        help='Catalog value including VAT used to estimate the employer cost of the vehicle.',
    )
