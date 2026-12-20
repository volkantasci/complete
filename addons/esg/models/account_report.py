# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class AccountReportEsg(models.Model):
    _inherit = "account.report"

    def _check_report_read_access(self):
        if (
            self.custom_handler_model_name == "esg.carbon.report.handler"
            and self.env.user.has_group("esg.esg_group_user")
        ):
            return
        return super()._check_report_read_access()

    def action_audit_cell(self, options: dict, params: dict):
        handler = self._get_custom_handler()
        if handler is not None and handler._name == "esg.carbon.report.handler":
            resolved = self.get_options(options)
            return handler.action_audit_cell(self, resolved, params)
        return super().action_audit_cell(options, params)
