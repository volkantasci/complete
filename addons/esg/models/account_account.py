# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models

ESG_VALID_ACCOUNT_TYPES = (
    "expense",
    "expense_other",
    "expense_direct_cost",
    "asset_fixed",
)


class AccountAccountEsg(models.Model):
    _inherit = "account.account"

    ESG_VALID_ACCOUNT_TYPES = ESG_VALID_ACCOUNT_TYPES

    @api.onchange("account_type")
    def _onchange_account_type(self):
        for account in self:
            if account.account_type and account.account_type not in ESG_VALID_ACCOUNT_TYPES:
                return {
                    "warning": {
                        "title": self.env._("Carbon Accounting Disabled"),
                        "message": self.env._(
                            "This account type is not eligible for carbon accounting. Saving the "
                            "account will remove its assignation rules and unlink the emission "
                            "factor from its journal items."
                        ),
                    }
                }
        return None

    def _esg_cleanup_links(self):
        accounts = self.filtered(lambda a: a.account_type not in ESG_VALID_ACCOUNT_TYPES)
        if not accounts:
            return
        self.env["esg.assignation.line"].sudo().search(
            [("account_id", "in", accounts.ids)]
        ).unlink()
        lines = self.env["account.move.line"].sudo().search(
            [("account_id", "in", accounts.ids), ("esg_emission_factor_id", "!=", False)]
        )
        if lines:
            lines.with_context(esg_skip_rule_learning=True).write(
                {"esg_emission_factor_id": False}
            )

    @api.model_create_multi
    def create(self, vals_list):
        accounts = super().create(vals_list)
        accounts._esg_cleanup_links()
        return accounts

    def write(self, vals):
        result = super().write(vals)
        if "account_type" in vals:
            self._esg_cleanup_links()
        return result
