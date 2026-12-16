# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class HrPayslipIso20022(models.Model):
    _inherit = "hr.payslip"

    iso20022_uetr = fields.Char(
        string="UETR",
        copy=False,
        help="End-to-end transaction reference written into the SEPA "
        "pain.001 salary file.",
    )

    def _get_iso20022_communication(self, bank_account=None):
        """Remittance text printed for this payslip payment."""
        self.ensure_one()
        chunks = (self.name or "", self.title or "")
        message = " ".join(
            piece.strip() for piece in chunks if piece and piece.strip()
        )
        if not message:
            message = "Salary %s" % (self.employee_id.name or "")
        return message.strip()[:140]

    def action_payslip_payment_report(self, export_format="sepa"):
        chosen = export_format or "sepa"
        return super().action_payslip_payment_report(export_format=chosen)
