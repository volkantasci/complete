# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The accounts a company values at a period's end, by code prefix."""
from odoo import api, fields, models
from odoo.exceptions import ValidationError

# money items of the uniform chart (VUK 280): cash, cheques, banks, receivables, notes,
# deposits and guarantees, loans, payables, and foreign-currency order advances (159, 259,
# 340, 440 per GİB private rulings and Danıştay case law); securities (11x), rediscounts
# and doubtful items are left out (see the design page)
TR_REVAL_DEFAULT_PREFIXES = (
    '100,101,102,103,108,'
    '120,121,126,127,131,132,133,135,136,159,'
    '220,221,226,231,232,233,235,236,259,'
    '300,301,303,304,309,320,321,326,329,331,332,333,335,336,340,'
    '400,401,405,409,420,421,426,429,431,432,433,436,440'
)
# banknotes in the till are valued at the banknote buying rate (Efektif Alış)
TR_REVAL_DEFAULT_CASH_PREFIXES = '100'


def tr_split_prefixes(text):
    """'100, 102 ,120' -> ['100', '102', '120'] (empty parts dropped)."""
    return [part.strip() for part in (text or '').split(',') if part.strip()]


class ResCompany(models.Model):
    _inherit = 'res.company'

    tr_reval_prefixes = fields.Char(
        string='Valued account prefixes', default=TR_REVAL_DEFAULT_PREFIXES,
        help='Comma-separated code prefixes of the accounts whose foreign-currency balances are '
             'valued at a period end (Kur Değerlemesi).')
    tr_reval_cash_prefixes = fields.Char(
        string='Cash account prefixes', default=TR_REVAL_DEFAULT_CASH_PREFIXES,
        help='Comma-separated code prefixes of the valued accounts holding banknotes, valued at '
             'the banknote buying rate (Efektif Alış) instead of the forex buying rate.')

    tr_reval_account_warning = fields.Char(compute='_compute_tr_reval_account_warning',
                                           string='Exchange accounts warning')

    @api.depends('income_currency_exchange_account_id', 'expense_currency_exchange_account_id')
    def _compute_tr_reval_account_warning(self):
        for company in self:
            company.tr_reval_account_warning = company._tr_reval_account_warning()

    def _tr_reval_account_warning(self):
        """A warning when the exchange gain and loss accounts are not 646 and 656."""
        self.ensure_one()
        if self.chart_template != 'tr':
            return False
        gain = self.income_currency_exchange_account_id.with_company(self).code or ''
        loss = self.expense_currency_exchange_account_id.with_company(self).code or ''
        if gain.startswith('646') and loss.startswith('656'):
            return False
        return self.env._(
            'The exchange gain and loss accounts of the company are %(gain)s and %(loss)s; the '
            'uniform chart books exchange gains to 646 Kambiyo Kârları and losses to 656 '
            'Kambiyo Zararları. Change them in the accounting settings (Default Accounts).',
            gain=gain or '-', loss=loss or '-')

    @api.constrains('tr_reval_prefixes', 'tr_reval_cash_prefixes')
    def _check_tr_reval_prefixes(self):
        for company in self:
            for prefix in (tr_split_prefixes(company.tr_reval_prefixes)
                           + tr_split_prefixes(company.tr_reval_cash_prefixes)):
                if not prefix.isdigit():
                    raise ValidationError(self.env._(
                        'An account prefix is made of digits only, not "%s".', prefix))
