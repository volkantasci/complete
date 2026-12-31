# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class AppointmentType(models.Model):
    _inherit = "appointment.type"

    create_opportunity = fields.Boolean(
        string="Create Opportunity",
        default=False,
        help="Create a CRM opportunity for each scheduled appointment and assign it to the "
        "responsible user.",
    )