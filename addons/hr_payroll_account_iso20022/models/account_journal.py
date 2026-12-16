# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from lxml import etree
from odoo import models


class AccountJournalIso20022Payroll(models.Model):
    _inherit = "account.journal"

    def _get_LclInstrm(
        self,
        PmtTpInf,
        journal,
        payments,
        payment_method_code=None,
    ):
        result = super()._get_LclInstrm(
            PmtTpInf,
            journal,
            payments,
            payment_method_code=payment_method_code,
        )
        # A salary file carries the SALA category purpose. The shipped
        # engine honours the sepa_payroll_sala context flag; this guard
        # covers engines that do not emit the element themselves.
        if self.env.context.get("sepa_payroll_sala"):
            if PmtTpInf.find("CtgyPurp") is None:
                purpose = etree.SubElement(PmtTpInf, "CtgyPurp")
                etree.SubElement(purpose, "Cd").text = "SALA"
        return result
