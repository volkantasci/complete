# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class CompleteFiscalAccount(models.Model):
    _inherit = 'account.account'

    fiscal_category_id = fields.Many2one(
        'account.fiscal.category', string='Fiscal Category',
        check_company=True, index=True,
    )
    rate_ids = fields.One2many(
        'account.account.fiscal.rate', 'related_account_id',
        string='Fiscal Rates',
    )
    current_rate = fields.Float(
        string='Current Fiscal Rate (%)', compute='_compute_current_rate',
        store=False,
    )

    @api.depends('rate_ids', 'rate_ids.rate', 'rate_ids.date_from')
    def _compute_current_rate(self):
        today = fields.Date.context_today(self)
        company = self.env.company
        for account in self:
            rates = account.rate_ids.filtered(
                lambda r: r.company_id == company and r.date_from <= today
            )
            account.current_rate = rates[0].rate if rates else 0.0

    @api.onchange('internal_group')
    def _onchange_internal_group_fiscal_category(self) -> None:
        if self.internal_group not in {"asset", "expense", "income"}:
            self.fiscal_category_id = False
