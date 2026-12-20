# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class ResCompanyEsg(models.Model):
    _inherit = "res.company"

    ESG_REPORT_DEFAULT_COMPANY = "esg_report_default_company"

    def _get_esg_report_default_company(self):
        param = self.env["ir.config_parameter"].sudo().get_str("esg.main_company_id")
        if param and str(param).isdigit():
            company = self.env["res.company"].browse(int(param)).exists()
            if company:
                return company
        return self.env.company
