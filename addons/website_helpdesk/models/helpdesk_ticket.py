# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class HelpdeskTicketPortal(models.Model):
    _inherit = "helpdesk.ticket"

    partner_company_name = fields.Char(
        string="Company Name",
        related="partner_id.parent_name",
        store=True,
        readonly=False,
    )

    def get_base_url(self):
        self.ensure_one()
        if self.team_id:
            return self.team_id.sudo().get_base_url()
        return super().get_base_url()
