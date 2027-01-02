# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class AppointmentType(models.Model):
    _inherit = "appointment.type"

    source_id = fields.Many2one(
        "utm.source",
        string="Source",
        help="Default acquisition source written on CRM opportunities created from this type.",
    )
    medium_id = fields.Many2one(
        "utm.medium",
        string="Medium",
        help="Default acquisition medium written on CRM opportunities created from this type.",
    )
    campaign_id = fields.Many2one(
        "utm.campaign",
        string="Campaign",
        help="Default campaign written on CRM opportunities created from this type.",
    )
