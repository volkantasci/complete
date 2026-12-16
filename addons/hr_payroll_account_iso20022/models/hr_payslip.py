# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class HrPayslipIso20022(models.Model):
    _inherit = "hr.payslip"

    iso20022_uetr = fields.Char(
        string="UETR",
        copy=False,
        help="Unique End-to-End Transaction Reference used in the SEPA "
        "pain.001 payment file.",
    )

    def _get_iso20022_communication(self, bank_account=None):
        """Return the remittance text used for this payslip payment."""
        self.ensure_one()
        parts = [self.name or "", self.title or ""]
        communication = " ".join(part.strip() for part in parts if part and part.strip())
        if not communication:
            communication = "Salary %s" % (self.employee_id.name or "")
        return communication.strip()[:140]

    def action_payslip_payment_report(self, export_format="sepa"):
        return super().action_payslip_payment_report(
            export_format=export_format or "sepa"
        )
