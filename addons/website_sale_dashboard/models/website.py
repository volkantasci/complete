# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, models


class Website(models.Model):
    _inherit = "website"

    @api.model
    def action_dashboard_redirect(self):
        if self.env.user.has_group("sales_team.group_sale_salesman"):
            return self.env["ir.actions.actions"]._for_xml_id(
                "website_sale_dashboard.sale_dashboard"
            )
        return super().action_dashboard_redirect()
