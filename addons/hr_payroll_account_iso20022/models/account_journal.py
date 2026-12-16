# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from lxml import etree
from odoo import models


class AccountJournalIso20022Payroll(models.Model):
    _inherit = "account.journal"

    def _get_LclInstrm(self, PmtTpInf, journal, payments, payment_method_code=None):
        res = super()._get_LclInstrm(
            PmtTpInf,
            journal,
            payments,
            payment_method_code=payment_method_code,
        )
        # Salary SEPA files must carry the SALA category purpose. The shipped
        # engine accepts the ``sepa_payroll_sala`` context flag (and keeps its
        # own hook for future versions); this fallback keeps the flag honoured
        # when the engine does not add the element itself.
        if self.env.context.get("sepa_payroll_sala") and PmtTpInf.find("CtgyPurp") is None:
            CtgyPurp = etree.SubElement(PmtTpInf, "CtgyPurp")
            etree.SubElement(CtgyPurp, "Cd").text = "SALA"
        return res
