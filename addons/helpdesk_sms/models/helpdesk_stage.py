# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class HelpdeskStageSms(models.Model):
    _inherit = "helpdesk.stage"

    sms_template_id = fields.Many2one(
        "sms.template",
        string="SMS Template",
        domain='[("model", "=", "helpdesk.ticket")]',
        ondelete="set null",
        help="SMS automatically sent to the customer when a ticket enters this stage.",
    )
