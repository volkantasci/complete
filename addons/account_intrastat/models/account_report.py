# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class AccountReport(models.Model):
    _inherit = "account.report"

    def _check_report_read_access(self):
        intrastat_reports = self.env["account.report"].search(
            [
                ("name", "in", ["Intrastat (Goods)", "Intrastat (Services)"]),
            ]
        )
        if self & intrastat_reports and self.env.user.has_group("account.group_account_invoice"):
            return
        return super()._check_report_read_access()

    def export_to_xlsx(self, options: dict) -> dict:
        self.ensure_one()
        handler = self._get_custom_handler()
        if handler is not None and handler._name == "account.intrastat.report.handler":
            return handler.export_to_xlsx(options, report=self)
        return super().export_to_xlsx(options)
