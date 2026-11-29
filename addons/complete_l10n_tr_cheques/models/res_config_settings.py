# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models

ACCOUNT_DOMAIN = ("[('account_type', 'not in', ('off_balance', 'asset_receivable', "
                  "'liability_payable'))]")


def _related(fname):
    return fields.Many2one(related=f'company_id.{fname}', readonly=False,
                           domain=ACCOUNT_DOMAIN)


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    tr_chq_portfolio_account_id = _related('tr_chq_portfolio_account_id')
    tr_chq_collection_account_id = _related('tr_chq_collection_account_id')
    tr_chq_collateral_account_id = _related('tr_chq_collateral_account_id')
    tr_chq_unpaid_account_id = _related('tr_chq_unpaid_account_id')
    tr_note_portfolio_account_id = _related('tr_note_portfolio_account_id')
    tr_note_collection_account_id = _related('tr_note_collection_account_id')
    tr_note_collateral_account_id = _related('tr_note_collateral_account_id')
    tr_note_unpaid_account_id = _related('tr_note_unpaid_account_id')
    tr_chq_issued_account_id = _related('tr_chq_issued_account_id')
    tr_note_issued_account_id = _related('tr_note_issued_account_id')
    tr_chq_bank_direct = fields.Boolean(related='company_id.tr_chq_bank_direct', readonly=False)
    tr_chq_journal_id = fields.Many2one(
        related='company_id.tr_chq_journal_id', readonly=False,
        domain="[('type', '=', 'general'), ('company_id', '=', company_id)]")

    def action_tr_chq_create_defaults(self):
        """Button of the settings: the default accounts and journal where a setting is empty."""
        self.company_id._tr_chq_setup()
        return {'type': 'ir.actions.client', 'tag': 'reload'}
