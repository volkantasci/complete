# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class CrmLead(models.Model):
    _inherit = "crm.lead"

    appointment_website_id = fields.Many2one(
        "website",
        string="Appointment Website",
        readonly=True,
        copy=False,
        ondelete="set null",
    )
