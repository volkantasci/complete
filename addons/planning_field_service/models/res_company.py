# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class FieldServiceResCompany(models.Model):
    _inherit = "res.company"

    field_service_confirmation_email = fields.Boolean(string="Confirmation Email", default=True)
    field_service_confirmation_mail_template_id = fields.Many2one(  # confirmation template
        "mail.template",
        string="Confirmation Email Template",
        ondelete="set null",
    )
