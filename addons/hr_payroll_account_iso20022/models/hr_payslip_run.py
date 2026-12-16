# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class HrPayslipRunIso20022(models.Model):
    _inherit = "hr.payslip.run"

    def action_payment_report(self, export_format="sepa"):
        chosen = export_format or "sepa"
        return super().action_payment_report(export_format=chosen)
