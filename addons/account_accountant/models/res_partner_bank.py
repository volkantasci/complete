# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class ResPartnerBank(models.Model):
    _inherit = "res.partner.bank"

    def _unlink_bank_accounts_if_unused(self):
        """Delete these partner bank accounts unless still referenced elsewhere."""
        candidates = self.exists()
        if not candidates:
            return
        statement_moves = self.env["account.move"].search([
            ("partner_bank_id", "in", candidates.ids),
            ("statement_line_id", "!=", False),
        ])
        if statement_moves:
            statement_moves.with_context(
                skip_account_move_synchronization=True
            ).write({"partner_bank_id": False})
        move_used = self.env["account.move"].search([
            ("partner_bank_id", "in", candidates.ids),
        ]).filtered(lambda m: not m.statement_line_id).mapped("partner_bank_id")
        pay_used = self.env["account.payment"].search([
            "|",
            ("partner_bank_id", "in", candidates.ids),
            ("return_partner_bank_id", "in", candidates.ids),
        ])
        pay_bank_ids = set(pay_used.mapped("partner_bank_id").ids) | set(
            pay_used.mapped("return_partner_bank_id").ids
        )
        company_bank = self.env["account.journal"].search([
            ("bank_account_id", "in", candidates.ids),
        ]).mapped("bank_account_id")
        company_partners = self.env["res.company"].search([]).mapped("partner_id")
        company_bank |= candidates.filtered(
            lambda bank: bank.partner_id in company_partners
        )
        used = (
            move_used
            | self.env["res.partner.bank"].browse(list(pay_bank_ids))
            | company_bank
        )
        to_delete = candidates - used
        if to_delete:
            to_delete.unlink()
