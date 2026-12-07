# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models

from .sepa_utils import validate_creditor_identifier


class ResCompany(models.Model):
    _inherit = "res.company"

    sdd_creditor_identifier = fields.Char(
        string="Creditor Identifier",
        help="Official EPC AT-02 SEPA Creditor Identifier issued by your banking authority.",
    )

    @api.constrains("sdd_creditor_identifier")
    def _check_sdd_creditor_identifier(self):
        for company in self:
            if company.sdd_creditor_identifier:
                validate_creditor_identifier(company.sdd_creditor_identifier)


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    sdd_creditor_identifier = fields.Char(
        related="company_id.sdd_creditor_identifier",
        string="Creditor Identifier",
        readonly=False,
    )
