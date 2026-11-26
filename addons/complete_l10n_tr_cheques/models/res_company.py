# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The accounts of each state of the portfolio, a setting of the company, and their defaults on
the uniform chart."""
from odoo import fields, models

# (company field, code, ledger template id, English name, Turkish name)
TR_PORTFOLIO_ACCOUNTS = (
    ('tr_chq_portfolio_account_id', '101001', 'tr101',
     'Cheques in portfolio', 'Portföydeki Çekler'),
    ('tr_chq_collection_account_id', '101002', 'tr101',
     'Cheques sent for collection', 'Tahsile Verilen Çekler'),
    ('tr_chq_collateral_account_id', '101003', 'tr101',
     'Cheques given as collateral', 'Teminata Verilen Çekler'),
    ('tr_chq_unpaid_account_id', '128001', 'tr128',
     'Cheques without funds', 'Karşılıksız Çekler'),
    ('tr_note_portfolio_account_id', '121001', 'tr121',
     'Notes in portfolio', 'Portföydeki Senetler'),
    ('tr_note_collection_account_id', '121002', 'tr121',
     'Notes sent for collection', 'Tahsile Verilen Senetler'),
    ('tr_note_collateral_account_id', '121003', 'tr121',
     'Notes given as collateral', 'Teminata Verilen Senetler'),
    ('tr_note_unpaid_account_id', '128002', 'tr128',
     'Protested notes', 'Protestolu Senetler'),
)
# the issued documents use the chart's own ledger accounts
TR_ISSUED_ACCOUNTS = (
    ('tr_chq_issued_account_id', 'tr103'),
    ('tr_note_issued_account_id', 'tr321'),
)
TR_JOURNAL_CODE = 'CSI'
TR_JOURNAL_NAMES = ('Cheque and Note Operations', 'Çek ve Senet İşlemleri')


def _account_field(string, help_text):
    return fields.Many2one(
        'account.account', string=string, help=help_text, check_company=True,
        domain="[('account_type', 'not in', ('off_balance', 'asset_receivable', "
               "'liability_payable'))]")


class ResCompany(models.Model):
    _inherit = 'res.company'

    tr_chq_portfolio_account_id = _account_field(
        'Cheques in Portfolio', 'Received cheques kept by the company (101).')
    tr_chq_collection_account_id = _account_field(
        'Cheques Sent for Collection', 'Received cheques handed to a bank for collection.')
    tr_chq_collateral_account_id = _account_field(
        'Cheques Given as Collateral', 'Received cheques handed to a bank as collateral.')
    tr_chq_unpaid_account_id = _account_field(
        'Unpaid Cheques', 'Received cheques returned without funds (karşılıksız).')
    tr_note_portfolio_account_id = _account_field(
        'Notes in Portfolio', 'Received notes kept by the company (121).')
    tr_note_collection_account_id = _account_field(
        'Notes Sent for Collection', 'Received notes handed to a bank for collection.')
    tr_note_collateral_account_id = _account_field(
        'Notes Given as Collateral', 'Received notes handed to a bank as collateral.')
    tr_note_unpaid_account_id = _account_field(
        'Protested Notes', 'Received notes not paid at due date and protested.')
    tr_chq_issued_account_id = _account_field(
        'Issued Cheques', 'Own cheques given to suppliers and not yet paid (103).')
    tr_note_issued_account_id = _account_field(
        'Issued Notes', 'Own notes given to suppliers and not yet paid (321).')
    tr_chq_journal_id = fields.Many2one(
        'account.journal', string='Cheque and Note Journal', check_company=True,
        domain="[('type', '=', 'general')]",
        help='The journal of the entries of the cheque and note operations.')

    def _tr_chq_setup(self):
        """Fill the portfolio settings of the companies on the Turkish chart: the sub-accounts
        are created where their code is missing, a setting already filled is kept."""
        for company in self.filtered(lambda c: c.chart_template == 'tr'):
            company._tr_chq_setup_one()

    def _tr_chq_setup_one(self):
        self.ensure_one()
        chart = self.env['account.chart.template'].with_company(self)
        Account = self.env['account.account'].with_company(self)
        has_tr = bool(self.env['res.lang']._lang_get('tr_TR'))
        values = {}
        for fname, code, ledger_ref, name, name_tr in TR_PORTFOLIO_ACCOUNTS:
            if self[fname]:
                continue
            account = Account.search(
                [('company_ids', 'parent_of', self.id), ('code', '=', code)], limit=1)
            if not account:
                ledger = chart.ref(ledger_ref, raise_if_not_found=False)
                account = Account.with_context(lang='en_US').create({
                    'code': code, 'name': name, 'account_type': 'asset_current',
                    'reconcile': False, 'company_ids': [(6, 0, self.ids)],
                    'parent_id': ledger.parent_id.id if ledger else False,
                })
                if has_tr:
                    account.update_field_translations('name', {'tr_TR': name_tr})
            values[fname] = account.id
        for fname, ledger_ref in TR_ISSUED_ACCOUNTS:
            if not self[fname]:
                ledger = chart.ref(ledger_ref, raise_if_not_found=False)
                if ledger:
                    values[fname] = ledger.id
        if not self.tr_chq_journal_id:
            Journal = self.env['account.journal']
            journal = Journal.search(
                [('company_id', '=', self.id), ('code', '=', TR_JOURNAL_CODE)], limit=1)
            if not journal:
                journal = Journal.with_context(lang='en_US').create({
                    'name': TR_JOURNAL_NAMES[0], 'code': TR_JOURNAL_CODE, 'type': 'general',
                    'company_id': self.id, 'show_on_dashboard': False,
                })
                if has_tr:
                    journal.update_field_translations('name', {'tr_TR': TR_JOURNAL_NAMES[1]})
            values['tr_chq_journal_id'] = journal.id
        if values:
            self.write(values)


class AccountChartTemplate(models.AbstractModel):
    _inherit = 'account.chart.template'

    def _post_load_data(self, template_code, company, template_data):
        result = super()._post_load_data(template_code, company, template_data)
        if template_code == 'tr':
            (company or self.env.company)._tr_chq_setup()
        return result
