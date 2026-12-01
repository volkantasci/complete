# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, models


class ResCompany(models.Model):
    _inherit = "res.company"

    def _create_helpdesk_team(self):
        Team = self.env["helpdesk.team"].sudo()
        for company in self:
            existing = Team.search([("company_id", "=", company.id)], limit=1)
            if not existing:
                Team.with_company(company).create(
                    {
                        "name": _("Customer Care"),
                        "company_id": company.id,
                        "resource_calendar_id": company.resource_calendar_id.id,
                    }
                )

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        companies._create_helpdesk_team()
        return companies
