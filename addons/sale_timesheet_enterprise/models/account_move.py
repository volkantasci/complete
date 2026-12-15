# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models
from odoo.fields import Domain


class AccountMove(models.Model):
    _inherit = "account.move"

    def _analytic_line_domain_get_invoiced_lines(self, so_lines):
        domain = super()._analytic_line_domain_get_invoiced_lines(so_lines)
        if self.env["ir.config_parameter"].sudo().get_str("sale.invoiced_timesheet") == "approved":
            domain = Domain.AND([domain, Domain("validated", "=", True)])
        return domain
