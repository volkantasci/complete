# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The valuation of foreign-currency balances on a lira company with the Community chart ``tr``.

The rates are TCMB bulletin records made in the test (never read from the network); the
Community's own rates (``res.currency.rate``) give the rates of the invoices and payments."""
from datetime import timedelta

from lxml import etree
from odoo import SUPERUSER_ID, Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, TransactionCase, new_test_user, tagged

END = '2025-12-31'


@tagged('post_install', '-at_install')
class TestTrRevaluation(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.try_currency = cls.env.ref('base.TRY')
        cls.usd = cls.env.ref('base.USD')
        cls.eur = cls.env.ref('base.EUR')
        (cls.try_currency | cls.usd | cls.eur).active = True
        cls.company = cls.tr_company('Değerleme Deneme A.Ş.')
        cls.other = cls.tr_company('Başka Şirket A.Ş.')
        cls.set_rate(cls.usd, '2025-12-01', 30.0, cls.other)
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=[cls.company.id]))
        cls.customer = cls.env['res.partner'].create({'name': 'Alıcı Ltd.'})
        cls.supplier = cls.env['res.partner'].create({'name': 'Satıcı GmbH'})
        cls.bank_journal = cls.env['account.journal'].search(
            [('company_id', '=', cls.company.id), ('type', '=', 'bank')], limit=1)
        cls.general = cls.env['account.journal'].search(
            [('company_id', '=', cls.company.id), ('type', '=', 'general')], limit=1)
        # the Community rates of the documents (liras per unit)
        for day, usd, eur in (('2025-12-01', 30.0, 35.0), ('2025-12-10', 31.0, 35.5),
                              ('2025-12-20', 30.0, 35.0), ('2025-12-31', 32.0, 36.0),
                              ('2026-01-15', 33.0, 37.0), ('2026-01-31', 31.0, 36.0),
                              ('2026-02-10', 33.0, 37.0)):
            cls.set_rate(cls.usd, day, usd, cls.company)
            cls.set_rate(cls.eur, day, eur, cls.company)
        # the TCMB bulletins: forex buying and banknote buying
        cls.bulletin('2025-12-31', {cls.usd: (32.0, 31.9), cls.eur: (36.0, 35.8)})
        cls.bulletin('2026-01-31', {cls.usd: (31.0, 30.9), cls.eur: (36.0, 35.8)})
        cls.accountant = new_test_user(
            cls.env, login='tr_reval_accountant',
            groups='base.group_user,account.group_account_user',
            company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])
        cls.env = cls.env(user=cls.accountant)

    # -- setup helpers ----------------------------------------------------------------------

    @classmethod
    def tr_company(cls, name):
        company = cls.env['res.company'].create({
            'name': name, 'country_id': cls.env.ref('base.tr').id,
            'currency_id': cls.try_currency.id})
        cls.env.user.company_ids |= company
        cls.env['account.chart.template'].try_loading('tr', company=company, install_demo=False)
        return company

    @classmethod
    def set_rate(cls, currency, day, liras, company):
        """The Community rate of the documents dated ``day``: Odoo 20 converts a document at the
        latest rate dated strictly before it, so the record is dated the day before."""
        cls.env['res.currency.rate'].sudo().create({
            'name': fields.Date.to_date(day) - timedelta(days=1), 'currency_id': currency.id,
            'company_id': company.id,
            'rate': 1.0 / liras})

    @classmethod
    def bulletin(cls, day, amounts):
        cls.env['l10n.tr.tcmb.bulletin'].sudo().create({
            'date': day, 'bulletin_number': day.replace('-', ''),
            'rate_ids': [Command.create({
                'currency_id': currency.id, 'unit': 1, 'forex_buying': forex,
                'forex_selling': forex + 0.1, 'banknote_buying': banknote,
                'banknote_selling': banknote + 0.2}) for currency, (forex, banknote)
                in amounts.items()]})

    def account(self, prefix, company=None):
        company = company or self.company
        accounts = self.env['account.account'].with_company(company).search([
            ('company_ids', 'parent_of', company.id), ('code', '=like', f'{prefix}%')])
        self.assertTrue(accounts, f'no account {prefix}')
        return accounts.sorted(lambda a: (len(a.code), a.code))[0]

    def invoice(self, partner, currency, amount, day, move_type='out_invoice', company=None):
        move = self.env['account.move'].with_company(company or self.company).create({
            'move_type': move_type, 'partner_id': partner.id, 'invoice_date': day,
            'date': day, 'currency_id': currency.id,
            'invoice_line_ids': [Command.create({
                'name': 'Hizmet', 'quantity': 1, 'price_unit': amount,
                'tax_ids': [Command.clear()]})]})
        move.action_post()
        return move

    def pay(self, invoice, day, amount, currency=None):
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoice.ids).create({
                'payment_date': day, 'amount': amount, 'group_payment': True,
                'currency_id': (currency or invoice.currency_id).id,
                'journal_id': self.bank_journal.id})
        return wizard._create_payments()

    def entry(self, day, *lines):
        """A posted entry: (account, balance, currency, amount in currency[, partner])."""
        move = self.env['account.move'].create({
            'move_type': 'entry', 'journal_id': self.general.id, 'date': day,
            'line_ids': [Command.create({
                'name': 'test', 'account_id': account.id, 'balance': balance,
                'currency_id': currency.id, 'amount_currency': amount_currency,
                'partner_id': more[0].id if more else False})
                for account, balance, currency, amount_currency, *more in lines]})
        move.action_post()
        return move

    def new_account(self, code, name, account_type, currency=None, reconcile=False):
        return self.env['account.account'].sudo().with_company(self.company).create({
            'code': code, 'name': name, 'account_type': account_type,
            'currency_id': currency.id if currency else False, 'reconcile': reconcile})

    def valuation(self, day=END, company=None):
        run = self.env['complete.tr.revaluation'].with_company(company or self.company).create(
            {'date': day, 'company_id': (company or self.company).id})
        run.action_tr_compute()
        return run

    def post(self, run):
        if not run.move_id:
            run.action_tr_create_entry()
        run.action_tr_post()
        self.assertEqual(run.state, 'posted')
        self.assertEqual(run.move_id.state, 'posted')
        return run.move_id

    def line_of(self, run, prefix, currency=None, partner=None):
        lines = run.line_ids.filtered(lambda line: (
            line.account_id.code.startswith(prefix)
            and (not currency or line.currency_id == currency)
            and (not partner or line.partner_id == partner)))
        self.assertEqual(len(lines), 1, f'one line on {prefix}')
        return lines

    def assert_line(self, line, amount_currency, book, rate, revalued, difference):
        self.assertAlmostEqual(line.amount_currency, amount_currency, places=2)
        self.assertAlmostEqual(line.book_balance, book, places=2)
        self.assertAlmostEqual(line.rate, rate, places=6)
        self.assertAlmostEqual(line.revalued, revalued, places=2)
        self.assertAlmostEqual(line.difference, difference, places=2)

    def balance(self, account, partner=None, company=None):
        domain = [('company_id', '=', (company or self.company).id),
                  ('parent_state', '=', 'posted'), ('account_id', '=', account.id)]
        if partner:
            domain.append(('partner_id', '=', partner.id))
        return round(sum(self.env['account.move.line'].search(domain).mapped('balance')), 2)

    def pnl(self, date_from=None, date_to=None, company=None):
        """The exchange result (646 and 656) of the period, debit-positive."""
        domain = [('company_id', '=', (company or self.company).id),
                  ('parent_state', '=', 'posted'),
                  ('account_id', 'in', (self.account('646') | self.account('656')).ids)]
        if date_from:
            domain.append(('date', '>=', date_from))
        if date_to:
            domain.append(('date', '<=', date_to))
        return round(sum(self.env['account.move.line'].search(domain).mapped('balance')), 2)

    def lines_of(self, moves):
        """[(the first three digits of the account, balance)] of the entries, sorted."""
        return sorted((ml.account_id.code[:3], round(ml.balance, 2)) for ml in moves.line_ids)

    def community_exchange(self):
        """The Community's exchange difference entries of the company."""
        return self.env['account.move'].search([
            ('company_id', '=', self.company.id), ('state', '=', 'posted'),
            ('journal_id', '=', self.company.currency_exchange_journal_id.id),
            ('tr_revaluation_id', '=', False)])

    def receivable_line(self, move):
        return move.line_ids.filtered(lambda ml: ml.account_id == self.account('120'))

    def assert_settled(self, account, partner):
        lines = self.env['account.move.line'].search([
            ('company_id', '=', self.company.id), ('parent_state', '=', 'posted'),
            ('account_id', '=', account.id), ('partner_id', '=', partner.id)])
        self.assertTrue(lines)
        for line in lines:
            self.assertAlmostEqual(line.amount_residual, 0.0, places=2, msg=line.name)
            self.assertAlmostEqual(line.amount_residual_currency, 0.0, places=2, msg=line.name)
        self.assertAlmostEqual(self.balance(account, partner), 0.0, places=2)

    # -- scenarios ----------------------------------------------------------------------------

    def test_receivable_gain_then_payment(self):
        """100 USD at 30, valued at 32 (gain 200), paid at 33: a further 100 at payment."""
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        receivable, gain = self.account('120'), self.account('646')
        run = self.valuation()
        line = self.line_of(run, '120', self.usd, self.customer)
        self.assert_line(line, 100.0, 3000.0, 32.0, 3200.0, 200.0)
        self.assertEqual(line.rate_kind, 'forex_buying')
        move = self.post(run)
        self.assertEqual(move.date.isoformat(), END)
        valued = move.line_ids.filtered(lambda ml: ml.account_id == receivable)
        self.assertRecordValues(valued, [{
            'debit': 200.0, 'credit': 0.0, 'amount_currency': 0.0, 'currency_id': self.usd.id,
            'partner_id': self.customer.id}])
        self.assertIn('32.0000', valued.name)
        self.assertIn('Forex Buying', valued.name)
        self.assertEqual(self.balance(gain), -200.0)
        self.pay(invoice, '2026-01-15', 100.0)
        self.assertEqual(self.balance(gain), -300.0)
        # the year's result is the valuation, the payment's the difference since it
        self.assertEqual(self.pnl(date_to=END), -200.0)
        self.assertEqual(self.pnl(date_from='2026-01-01'), -100.0)
        self.assertEqual(self.balance(self.account('656')), 0.0)
        self.assertEqual(len(run.correction_move_ids), 1)
        self.assert_settled(receivable, self.customer)
        self.assertIn(invoice.payment_state, ('paid', 'in_payment'))

    def test_reversal_before_payment(self):
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        gain = self.account('646')
        run = self.valuation()
        self.post(run)
        run.action_tr_reverse()
        self.assertEqual(run.state, 'reversed')
        self.assertEqual(run.reversal_move_id.state, 'posted')
        self.assertEqual(run.reversal_move_id.date.isoformat(), END)
        self.assertEqual(self.balance(gain), 0.0)
        self.pay(invoice, '2026-01-15', 100.0)
        self.assertEqual(self.balance(gain), -300.0)
        self.assert_settled(self.account('120'), self.customer)
        # a reversed run is not reversed twice; a new run proposes the valuation again
        with self.assertRaises(UserError):
            run.action_tr_reverse()

    def test_reversal_refused_after_payment(self):
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        run = self.valuation()
        self.post(run)
        self.pay(invoice, '2026-01-15', 100.0)
        with self.assertRaises(UserError):
            run.action_tr_reverse()
        with self.assertRaises(UserError):
            run.move_id.button_draft()

    def test_payable_loss_then_payment(self):
        """100 EUR billed at 35, valued at 36 (loss 100), paid at 37: a further loss of 100."""
        bill = self.invoice(self.supplier, self.eur, 100.0, '2025-12-01', 'in_invoice')
        payable, loss = self.account('320'), self.account('656')
        run = self.valuation()
        line = self.line_of(run, '320', self.eur, self.supplier)
        self.assert_line(line, -100.0, -3500.0, 36.0, -3600.0, -100.0)
        move = self.post(run)
        self.assertRecordValues(move.line_ids.filtered(lambda ml: ml.account_id == loss),
                                [{'debit': 100.0, 'credit': 0.0}])
        self.assertRecordValues(move.line_ids.filtered(lambda ml: ml.account_id == payable),
                                [{'debit': 0.0, 'credit': 100.0, 'amount_currency': 0.0}])
        self.assertEqual(self.balance(self.account('646')), 0.0)
        self.pay(bill, '2026-01-15', 100.0)
        self.assertEqual(self.balance(loss), 200.0)
        self.assertEqual(self.balance(self.account('646')), 0.0)
        self.assert_settled(payable, self.supplier)

    def test_receivable_loss_matched_at_once(self):
        """A loss on a receivable is matched with the invoice when the run is posted."""
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-20')
        self.set_rate(self.usd, '2026-01-20', 29.0, self.company)
        self.bulletin('2026-01-20', {self.usd: (29.0, 28.9)})
        receivable, loss = self.account('120'), self.account('656')
        run = self.valuation('2026-01-20')
        self.assert_line(self.line_of(run, '120', self.usd), 100.0, 3000.0, 29.0, 2900.0, -100.0)
        self.post(run)
        line = invoice.line_ids.filtered(lambda ml: ml.account_id == receivable)
        self.assertAlmostEqual(line.amount_residual, 2900.0, places=2)
        self.assertAlmostEqual(line.amount_residual_currency, 100.0, places=2)
        self.assertEqual(self.balance(loss), 100.0)
        # paid at 29: no further difference
        self.pay(invoice, '2026-01-20', 100.0)
        self.assertEqual(self.balance(loss), 100.0)
        self.assertEqual(self.balance(self.account('646')), 0.0)
        self.assert_settled(receivable, self.customer)

    def test_partly_paid_before_valuation(self):
        """100 USD at 30, 40 USD paid at 31 (gain 40), the rest valued at 32: 60 x 2 = 120."""
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        payment = self.pay(invoice, '2025-12-10', 40.0)
        transit = payment.move_id.line_ids.filtered(
            lambda ml: ml.account_id != self.account('120')).account_id
        gain = self.account('646')
        self.assertEqual(self.balance(gain), -40.0)
        run = self.valuation()
        self.assert_line(self.line_of(run, '120', self.usd, self.customer),
                         60.0, 1800.0, 32.0, 1920.0, 120.0)
        # the payment received is still in transit (outstanding receipts, 102), in USD:
        # valued as money too
        self.assertTrue(transit.code.startswith('102'))
        self.assert_line(self.line_of(run, transit.code, self.usd),
                         40.0, 1240.0, 32.0, 1280.0, 40.0)
        self.post(run)
        self.assertEqual(self.balance(gain), -200.0)
        self.pay(invoice, '2026-01-15', 60.0)
        # 60 x (33 - 32) at payment
        self.assertEqual(self.balance(gain), -260.0)
        self.assert_settled(self.account('120'), self.customer)

    def test_partly_paid_after_valuation(self):
        """Valued at 32, half paid at 33 uses half the valuation: gain 50, then 50 again."""
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        receivable, gain = self.account('120'), self.account('646')
        self.post(self.valuation())
        self.pay(invoice, '2026-01-15', 50.0)
        self.assertEqual(self.balance(gain), -250.0)
        # the rest is carried at the valued rate: 50 x 32
        self.assertAlmostEqual(self.balance(receivable, self.customer), 1600.0, places=2)
        line = invoice.line_ids.filtered(lambda ml: ml.account_id == receivable)
        self.assertAlmostEqual(line.amount_residual_currency, 50.0, places=2)
        # a run at the same rate finds nothing to do
        self.bulletin('2026-01-16', {self.usd: (32.0, 31.9)})
        self.assertFalse(self.valuation('2026-01-16').line_ids.filtered(
            lambda vl: vl.account_id == receivable))
        self.pay(invoice, '2026-02-10', 50.0)
        self.assertEqual(self.balance(gain), -300.0)
        self.assert_settled(receivable, self.customer)

    def test_bank_and_cash_in_two_currencies(self):
        """A EUR bank account at Döviz Alış, USD cash at Efektif Alış."""
        bank = self.new_account('102100', 'Banka EUR', 'asset_cash', self.eur)
        cash = self.new_account('100100', 'Kasa USD', 'asset_cash', self.usd)
        capital = self.account('500')
        self.entry('2025-12-01', (bank, 35000.0, self.eur, 1000.0),
                   (capital, -35000.0, self.try_currency, -35000.0))
        self.entry('2025-12-01', (cash, 1500.0, self.usd, 50.0),
                   (capital, -1500.0, self.try_currency, -1500.0))
        run = self.valuation()
        bank_line = self.line_of(run, '102100')
        self.assert_line(bank_line, 1000.0, 35000.0, 36.0, 36000.0, 1000.0)
        self.assertEqual(bank_line.rate_kind, 'forex_buying')
        cash_line = self.line_of(run, '100100')
        self.assert_line(cash_line, 50.0, 1500.0, 31.9, 1595.0, 95.0)
        self.assertEqual(cash_line.rate_kind, 'banknote_buying')
        self.assertEqual(run.total_gain, 1095.0)
        move = self.post(run)
        gains = move.line_ids.filtered(lambda ml: ml.account_id == self.account('646'))
        self.assertEqual(round(sum(gains.mapped('balance')), 2), -1095.0)
        self.assertEqual(len(gains), 2, 'one counterpart per currency and rate')
        self.assertIn('Banknote Buying', cash_line._tr_label())
        self.assertEqual(self.balance(bank), 36000.0)
        self.assertEqual(self.balance(cash), 1595.0)

    def test_two_currencies_on_one_account(self):
        self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        self.invoice(self.customer, self.eur, 200.0, '2025-12-01')
        other = self.new_account('108100', 'Diğer hazır değerler', 'asset_current')
        capital = self.account('500')
        self.entry('2025-12-01', (other, 3000.0, self.usd, 100.0),
                   (other, 3500.0, self.eur, 100.0),
                   (capital, -6500.0, self.try_currency, -6500.0))
        run = self.valuation()
        self.assert_line(self.line_of(run, '120', self.usd), 100.0, 3000.0, 32.0, 3200.0, 200.0)
        self.assert_line(self.line_of(run, '120', self.eur), 200.0, 7000.0, 36.0, 7200.0, 200.0)
        self.assert_line(self.line_of(run, '108100', self.usd), 100.0, 3000.0, 32.0, 3200.0,
                         200.0)
        self.assert_line(self.line_of(run, '108100', self.eur), 100.0, 3500.0, 36.0, 3600.0,
                         100.0)
        move = self.post(run)
        self.assertEqual(len(move.line_ids.filtered(
            lambda ml: ml.account_id == self.account('120'))), 2)

    def test_editable_rate_recomputes(self):
        self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        run = self.valuation()
        line = self.line_of(run, '120', self.usd)
        line.rate = 32.5
        self.assert_line(line, 100.0, 3000.0, 32.5, 3250.0, 250.0)
        move = self.post(run)
        self.assertEqual(self.balance(self.account('646')), -250.0)
        self.assertIn('32.5000', move.line_ids[0].name)
        with self.assertRaises(UserError):
            line.rate = 33.0

    def test_missing_rate(self):
        self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        run = self.valuation('2025-12-15')
        line = self.line_of(run, '120', self.usd)
        self.assertEqual(line.rate, 0.0)
        with self.assertRaises(UserError):
            run.action_tr_create_entry()
        line.rate = 30.5
        self.post(run)
        self.assertEqual(self.balance(self.account('646')), -50.0)

    def test_second_run(self):
        """A second run on the same date proposes only what changed."""
        self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        self.post(self.valuation())
        second = self.valuation()
        self.assertFalse(second.line_ids)
        with self.assertRaises(UserError):
            second.action_tr_create_entry()
        self.invoice(self.customer, self.usd, 50.0, '2025-12-20')
        third = self.valuation()
        self.assert_line(self.line_of(third, '120', self.usd), 150.0, 4700.0, 32.0, 4800.0,
                         100.0)
        self.post(third)
        self.assertEqual(self.balance(self.account('646')), -300.0)

    def test_second_run_lower_rate_then_payment(self):
        """Valued at 32 (+200), at 31 a month later (-100), paid at 33: 300 in all."""
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        gain = self.account('646')
        self.post(self.valuation())
        later = self.valuation('2026-01-31')
        self.assert_line(self.line_of(later, '120', self.usd), 100.0, 3200.0, 31.0, 3100.0,
                         -100.0)
        self.post(later)
        self.assertEqual(self.balance(gain), -200.0)
        self.assertEqual(self.balance(self.account('656')), 100.0)
        self.assertAlmostEqual(self.balance(self.account('120'), self.customer), 3100.0, places=2)
        # the earlier run is reversed only after the later one
        first = self.env['complete.tr.revaluation'].search(
            [('date', '=', END), ('company_id', '=', self.company.id)])
        with self.assertRaises(UserError):
            first.action_tr_reverse()
        self.pay(invoice, '2026-02-10', 100.0)
        # 300 at payment less the 100 still open of the first run's 200
        self.assertEqual(self.balance(gain), -400.0)
        self.assertEqual(self.balance(self.account('656')), 100.0)
        self.assert_settled(self.account('120'), self.customer)

    def test_items_on_both_sides_of_the_rate(self):
        """Two invoices at 30 and 33 valued at 32: +200 and -100, each matched to its invoice."""
        first = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        self.set_rate(self.usd, '2025-12-05', 33.0, self.company)
        second = self.invoice(self.customer, self.usd, 100.0, '2025-12-05')
        run = self.valuation()
        self.assert_line(self.line_of(run, '120', self.usd), 200.0, 6300.0, 32.0, 6400.0, 100.0)
        # the totals are what the entry books, 646 and 656 gross
        run.action_tr_create_entry()
        self.assertEqual((run.total_gain, run.total_loss), (200.0, 100.0))
        move = self.post(run)
        self.assertEqual(self.balance(self.account('646')), -200.0)
        self.assertEqual(self.balance(self.account('656')), 100.0)
        valued = move.line_ids.filtered(lambda ml: ml.account_id == self.account('120'))
        self.assertEqual(sorted(valued.mapped('balance')), [-100.0, 200.0])
        receivable = self.account('120')
        line = second.line_ids.filtered(lambda ml: ml.account_id == receivable)
        self.assertAlmostEqual(line.amount_residual, 3200.0, places=2)
        # each paid at 33: 100 more on the first, nothing on the second
        self.pay(second, '2026-01-15', 100.0)
        self.pay(first, '2026-01-15', 100.0)
        # 100 on the second (carried at 32), 300 less 200 taken back on the first
        self.assertEqual(self.balance(self.account('646')), -400.0)
        self.assertEqual(self.balance(self.account('656')), 100.0)
        self.assert_settled(receivable, self.customer)

    def test_fx_advances_valued_by_default_and_configurable(self):
        """Per GİB VUK 280 private rulings, FX advances (159, 259, 340, 440) are valued by
        default and can still be excluded per company if fixed-price non-monetary."""
        advance_given, advance_taken = self.account('159'), self.account('340')
        bank = self.account('102')
        self.entry('2025-12-01', (advance_given, 3000.0, self.usd, 100.0, self.supplier),
                   (bank, -3000.0, self.try_currency, -3000.0))
        self.entry('2025-12-01', (advance_taken, -3500.0, self.eur, -100.0, self.customer),
                   (bank, 3500.0, self.try_currency, 3500.0))
        run = self.valuation()
        self.assert_line(self.line_of(run, '159'), 100.0, 3000.0, 32.0, 3200.0, 200.0)
        self.assert_line(self.line_of(run, '340'), -100.0, -3500.0, 36.0, -3600.0, -100.0)
        # Excluding 159/340 in company settings leaves FX advances out
        filtered = ','.join(
            p for p in self.company.tr_reval_prefixes.split(',')
            if p not in ('159', '259', '340', '440')
        )
        self.company.sudo().tr_reval_prefixes = filtered
        run_excl = self.valuation()
        self.assertFalse(run_excl.line_ids)

    def test_year_end_after_payment(self):
        """Valued for 31 December after a January payment: the year gets 200, January 100."""
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        self.pay(invoice, '2026-01-15', 100.0)
        self.assertEqual(self.pnl(), -300.0)
        run = self.valuation()
        self.assert_line(self.line_of(run, '120', self.usd), 100.0, 3000.0, 32.0, 3200.0, 200.0)
        self.post(run)
        self.assertEqual(self.pnl(date_to=END), -200.0)
        self.assertEqual(self.pnl(date_from='2026-01-01'), -100.0)
        correction = run.correction_move_ids
        self.assertEqual(len(correction), 1)
        self.assertGreater(correction.date.isoformat(), END)
        self.assert_settled(self.account('120'), self.customer)
        # the corrections made at posting are reversed with the run
        run.action_tr_reverse()
        self.assertEqual(self.pnl(), -300.0)
        self.assert_settled(self.account('120'), self.customer)

    def test_year_end_after_partial_payment(self):
        """40 of 100 USD paid in January before the run: 80 taken back, 120 stays open."""
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        self.pay(invoice, '2026-01-15', 40.0)
        run = self.valuation()
        self.assert_line(self.line_of(run, '120', self.usd), 100.0, 3000.0, 32.0, 3200.0, 200.0)
        self.post(run)
        self.assertEqual(self.pnl(date_to=END), -200.0)
        # 40 x (33 - 32) in January
        self.assertEqual(self.pnl(date_from='2026-01-01'), -40.0)
        # the rest carried at the valued rate: 60 x 32
        self.assertAlmostEqual(self.balance(self.account('120'), self.customer), 1920.0, places=2)
        self.pay(invoice, '2026-02-10', 60.0)
        self.assertEqual(self.pnl(), -300.0)
        self.assert_settled(self.account('120'), self.customer)

    def test_reversal_dated_later_does_not_block(self):
        """A run reversed on 10 January counts as never posted for a run of 5 January."""
        self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        run = self.valuation()
        self.post(run)
        run.reversal_date = '2026-01-10'
        run.action_tr_reverse()
        self.assertEqual(run.reversal_move_id.date.isoformat(), '2026-01-10')
        later = self.valuation('2026-01-05')
        self.assert_line(self.line_of(later, '120', self.usd), 100.0, 3000.0, 32.0, 3200.0,
                         200.0)
        self.post(later)
        self.assertEqual(self.pnl(), -200.0)

    def test_payment_for_two_invoices(self):
        """150 USD at 33 for invoices of 100 and 200 USD valued at 32: the Community settles
        the first and a quarter of the second; each valuation is taken back as settled."""
        first = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        second = self.invoice(self.customer, self.usd, 200.0, '2025-12-01')
        self.post(self.valuation())
        self.assertEqual(self.pnl(), -600.0)
        self.pay(first | second, '2026-01-15', 150.0)
        settled = [abs(self.receivable_line(m).amount_residual_currency) for m in first | second]
        self.assertEqual(sorted(settled), [0.0, 150.0])
        # 150 settled at 33, 150 open at 32: 600 + 150 x (33 - 32)
        self.assertEqual(self.pnl(), -750.0)
        self.assertAlmostEqual(self.balance(self.account('120'), self.customer), 4800.0, places=2)
        self.pay(second, '2026-02-10', 150.0)
        self.assertEqual(self.pnl(), -900.0)
        self.assert_settled(self.account('120'), self.customer)

    def test_partial_payment_for_two_invoices(self):
        first = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        second = self.invoice(self.customer, self.usd, 200.0, '2025-12-01')
        self.post(self.valuation())
        self.pay(first | second, '2026-01-15', 50.0)
        # 50 settled at 33, 250 open at 32
        self.assertEqual(self.pnl(), -650.0)
        self.assertAlmostEqual(self.balance(self.account('120'), self.customer), 8000.0, places=2)

    def test_credit_note_and_invoice(self):
        """A valued credit note of 40 USD (at 31) matched with a valued invoice of 100 (at 30):
        what stays open is 60 USD at 32, and the result is what the books show for it."""
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        credit_note = self.invoice(self.customer, self.usd, 40.0, '2025-12-10', 'out_refund')
        run = self.valuation()
        self.assert_line(self.line_of(run, '120', self.usd), 60.0, 1760.0, 32.0, 1920.0, 160.0)
        move = self.post(run)
        # the invoice's +200 and the credit note's -40 (40 USD credited at 31, worth 1280)
        self.assertEqual(self.lines_of(move), [
            ('120', -40.0), ('120', 200.0), ('646', -200.0), ('656', 40.0)])
        (self.receivable_line(invoice) | self.receivable_line(credit_note)).reconcile()
        # the matching takes 40 of the invoice's 100 USD (80 of its 200) and the whole credit
        # note (its 40); the Community's exchange difference of the matching is offset first
        self.assertEqual(self.lines_of(self.community_exchange()),
                         [('120', 40.0), ('646', -40.0)])
        # the invoice's 80 and the credit note's 40 taken back; the profit of the first
        # offsets the Community's 40 on 646, the rest goes by side
        self.assertEqual(self.lines_of(run.correction_move_ids), [
            ('120', -80.0), ('120', 40.0), ('646', -40.0), ('646', 40.0), ('656', 40.0)])
        # 3000 invoiced, 1240 credited, 60 USD open worth 1920
        self.assertEqual(self.pnl(), -160.0)
        self.assertAlmostEqual(self.balance(self.account('120'), self.customer), 1920.0, places=2)
        self.pay(invoice, '2026-01-15', 60.0)
        self.assertEqual(self.pnl(), -220.0)
        self.assert_settled(self.account('120'), self.customer)

    def test_payment_in_lira_for_a_usd_invoice(self):
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        self.post(self.valuation())
        self.pay(invoice, '2026-01-15', 3300.0, self.try_currency)
        self.assertEqual(self.pnl(), -300.0)
        self.assertEqual(self.pnl(date_from='2026-01-01'), -100.0)
        self.assert_settled(self.account('120'), self.customer)

    def test_payment_in_euro_for_a_usd_invoice(self):
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        run = self.valuation()
        self.post(run)
        valuation_line = self.receivable_line(run.move_id)
        self.pay(invoice, '2026-01-15', 90.0, self.eur)
        line = self.receivable_line(invoice)
        self.assertAlmostEqual(line.amount_residual_currency, 0.0, places=2)
        self.assertAlmostEqual(valuation_line.amount_residual, 0.0, places=2)
        # the whole valuation is taken back: the invoice is settled whatever the currency
        self.assertEqual(len(run.correction_move_ids), 1)
        correction = run.correction_move_ids.line_ids.filtered(
            lambda ml: ml.account_id == self.account('120'))
        self.assertEqual(correction.balance, -200.0)
        community = self.community_exchange()
        community_result = round(sum(community.line_ids.filtered(
            lambda ml: ml.account_id in (self.account('646') | self.account('656'))).mapped(
            'balance')), 2)
        self.assertEqual(self.pnl(), community_result)
        payment_line = self.env['account.move.line'].search([
            ('company_id', '=', self.company.id), ('parent_state', '=', 'posted'),
            ('account_id', '=', self.account('120').id), ('currency_id', '=', self.eur.id)])
        self.assertEqual({
            'december': self.pnl(date_to=END),
            'january': self.pnl(date_from='2026-01-01'),
            'community': self.lines_of(community),
            'correction': self.lines_of(run.correction_move_ids),
            'correction_date': run.correction_move_ids.date.isoformat(),
            'payment': (payment_line.balance, payment_line.amount_currency),
            'payment_open': (payment_line.amount_residual, payment_line.amount_residual_currency),
        }, {
            # the valuation's gain of 31 December
            'december': -200.0,
            # the Community matches the EUR payment with the USD invoice in liras, at the
            # invoice's 3000: no exchange difference, the invoice settled in full, and the
            # whole valuation taken back by side (a debit, to 656) at the end of January
            'january': 200.0,
            'community': [],
            'correction': [('120', -200.0), ('656', 200.0)],
            'correction_date': '2026-01-31',
            # 90 EUR at 37; 330 liras (8.92 EUR) of it stay open on the customer
            'payment': (-3330.0, -90.0),
            'payment_open': (-330.0, -8.92),
        })

    def test_credit_note_cancelling_a_valued_invoice(self):
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        self.post(self.valuation())
        # the credit note takes the invoice's amounts (3000 for 100 USD)
        invoice._reverse_moves([{'date': '2026-01-15', 'invoice_date': '2025-12-01'}],
                               cancel=True)
        self.assertEqual(self.pnl(), 0.0)
        self.assertEqual(self.balance(self.account('600')), 0.0)
        self.assert_settled(self.account('120'), self.customer)

    def test_unreconcile_then_other_invoice(self):
        """A billing user undoes the payment of a valued invoice and uses it for another."""
        valued = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        self.post(self.valuation())
        other = self.invoice(self.customer, self.usd, 100.0, '2026-01-15')
        payment = self.pay(valued, '2026-01-15', 100.0)
        self.assertEqual(self.pnl(), -300.0)
        billing = new_test_user(
            self.env, login='tr_reval_billing',
            groups='base.group_user,account.group_account_invoice',
            company_id=self.company.id, company_ids=[Command.set(self.company.ids)])
        payment_line = payment.move_id.line_ids.filtered(
            lambda ml: ml.account_id == self.account('120'))
        payment_line.with_user(billing).remove_move_reconcile()
        self.assertEqual(self.pnl(), -200.0)
        line = self.receivable_line(valued)
        self.assertAlmostEqual(line.amount_residual, 3000.0, places=2)
        self.assertAlmostEqual(line.amount_residual_currency, 100.0, places=2)
        payment_line.invalidate_recordset()
        (payment_line | self.receivable_line(other)).reconcile()
        self.assertEqual(self.pnl(), -200.0)
        share = self.env['complete.tr.revaluation.share'].sudo().search(
            [('item_line_id', '=', line.id)])
        self.assertEqual(share.amount_open, 200.0)
        # the valued invoice and its valuation are what is left: 100 USD at 32
        self.assertAlmostEqual(self.balance(self.account('120'), self.customer), 3200.0,
                               places=2)
        self.pay(valued, '2026-02-10', 100.0)
        self.assertEqual(self.pnl(), -300.0)
        self.assert_settled(self.account('120'), self.customer)

    def test_matching_other_lines_leaves_the_valuation_alone(self):
        """Closing and opening lines of the same partner and currency matched together (as
        the year-end closing does) do not take the valuation back."""
        self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        run = self.valuation()
        self.post(run)
        receivable = self.account('120')
        closing = self.entry('2025-12-31', (receivable, -3200.0, self.usd, -100.0, self.customer),
                             (self.account('690'), 3200.0, self.try_currency, 3200.0))
        opening = self.entry('2026-01-01', (receivable, 3200.0, self.usd, 100.0, self.customer),
                             (self.account('690'), -3200.0, self.try_currency, -3200.0))
        (closing.line_ids | opening.line_ids).filtered(
            lambda ml: ml.account_id == receivable).reconcile()
        self.assertFalse(run.correction_move_ids)
        share = self.env['complete.tr.revaluation.share'].sudo().search([('run_id', '=', run.id)])
        self.assertEqual(share.amount_open, 200.0)

    def test_gains_and_losses_kept_apart(self):
        """One partner's gain and another's loss in the same currency go to 646 and 656."""
        self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        self.set_rate(self.usd, '2025-12-05', 33.0, self.company)
        self.invoice(self.supplier, self.usd, 100.0, '2025-12-05')
        move = self.post(self.valuation())
        self.assertEqual(move.line_ids.filtered(
            lambda ml: ml.account_id == self.account('646')).balance, -200.0)
        self.assertEqual(move.line_ids.filtered(
            lambda ml: ml.account_id == self.account('656')).balance, 100.0)

    def test_exchange_accounts_warning(self):
        run = self.env['complete.tr.revaluation'].create({'date': END})
        self.assertFalse(run.account_warning)
        self.company.sudo().income_currency_exchange_account_id = self.account('649')
        run.invalidate_recordset(['account_warning'])
        self.assertIn('646', run.account_warning)

    def test_undone_year_end_payment_then_reversal(self):
        """A correction reversed when its payment is undone is not reversed again with the
        run."""
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        payment = self.pay(invoice, '2026-01-15', 100.0)
        run = self.valuation()
        self.post(run)
        correction = run.correction_move_ids
        self.assertEqual(len(correction), 1)
        payment.move_id.line_ids.filtered(
            lambda ml: ml.account_id == self.account('120')).remove_move_reconcile()
        self.assertEqual(len(correction.reversal_move_ids), 1)
        self.assertEqual(self.pnl(), -200.0)
        run.action_tr_reverse()
        self.assertEqual(run.state, 'reversed')
        self.assertEqual(len(correction.reversal_move_ids), 1)
        self.assertEqual(self.pnl(), 0.0)
        line = self.receivable_line(invoice)
        self.assertAlmostEqual(line.amount_residual, 3000.0, places=2)
        self.assertAlmostEqual(line.amount_residual_currency, 100.0, places=2)

    def test_undone_payment_after_lock_date(self):
        """The reversal of a correction moves past a lock date, as the Community's does."""
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        run = self.valuation()
        self.post(run)
        payment = self.pay(invoice, '2026-01-15', 100.0)
        correction = run.correction_move_ids
        self.assertEqual(correction.date.isoformat(), '2026-01-31')
        self.company.sudo().fiscalyear_lock_date = '2026-01-31'
        payment.move_id.line_ids.filtered(
            lambda ml: ml.account_id == self.account('120')).remove_move_reconcile()
        self.assertEqual(correction.reversal_move_ids.date.isoformat(), '2026-02-01')
        self.assertEqual(self.pnl(), -200.0)

    def test_corrections_use_the_run_journal_and_accounts(self):
        """A payment dated before the valuation date but entered after posting: the
        correction lands in the old period, with the run's journal and accounts even if the
        company's settings were emptied since."""
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        run = self.valuation()
        self.post(run)
        journal = run.move_id.journal_id
        self.company.sudo().write({'currency_exchange_journal_id': False})
        # paid on 20 December at 30, the invoice's rate: no Community exchange difference
        self.pay(invoice, '2025-12-20', 100.0)
        correction = run.correction_move_ids
        self.assertEqual(correction.journal_id, journal)
        self.assertLessEqual(correction.date.isoformat(), END)
        self.assertEqual(self.pnl(date_to=END), 0.0)
        self.assert_settled(self.account('120'), self.customer)

    def test_entry_refused_without_journal_or_accounts(self):
        self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        run = self.valuation()
        run.journal_id = False
        self.company.sudo().currency_exchange_journal_id = False
        with self.assertRaises(UserError):
            run.action_tr_create_entry()
        run.journal_id = self.general
        self.company.sudo().expense_currency_exchange_account_id = False
        with self.assertRaises(UserError):
            run.action_tr_create_entry()

    def test_one_payment_settles_two_valued_invoices(self):
        """300 USD at 33 for two invoices valued at 32: each partial's Community exchange
        difference is offset by its own correction; January shows 300, 656 nothing."""
        first = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        second = self.invoice(self.customer, self.usd, 200.0, '2025-12-01')
        run = self.valuation()
        self.post(run)
        self.pay(first | second, '2026-01-15', 300.0)
        self.assertEqual(len(run.correction_move_ids), 2)
        self.assertEqual(self.pnl(), -900.0)
        self.assertEqual(self.pnl(date_from='2026-01-01'), -300.0)
        self.assertEqual(self.balance(self.account('656')), 0.0)
        self.assert_settled(self.account('120'), self.customer)

    def test_second_run_over_a_corrected_item(self):
        """Valued at 32, half paid at 33 (corrected), valued again at 31, then paid."""
        # receivables only: the payment in transit on 102 would be valued at 31 too
        self.company.sudo().tr_reval_prefixes = '120'
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        self.post(self.valuation())
        self.pay(invoice, '2026-01-15', 50.0)
        self.assertEqual(self.pnl(), -250.0)
        later = self.valuation('2026-01-31')
        self.assert_line(self.line_of(later, '120', self.usd), 50.0, 1600.0, 31.0, 1550.0,
                         -50.0)
        self.post(later)
        self.assertAlmostEqual(self.balance(self.account('120'), self.customer), 1550.0,
                               places=2)
        self.assertEqual(self.balance(self.account('646')), -250.0)
        self.assertEqual(self.balance(self.account('656')), 50.0)
        self.pay(invoice, '2026-02-10', 50.0)
        self.assertEqual(self.balance(self.account('646')), -350.0)
        self.assertEqual(self.balance(self.account('656')), 50.0)
        self.assert_settled(self.account('120'), self.customer)

    def test_bank_statement_reconciliation(self):
        """A statement line of 3300 TRY for 100 USD matched with the valued invoice in the
        reconciliation widget of account_reconcile_oca: 300 in all."""
        Line = self.env['account.bank.statement.line']
        if 'add_account_move_line_id' not in Line._fields:
            self.skipTest('account_reconcile_oca is not installed')
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        self.post(self.valuation())
        statement_line = Line.create({
            'journal_id': self.bank_journal.id, 'date': '2026-01-15', 'payment_ref': 'USD',
            'partner_id': self.customer.id, 'amount': 3300.0, 'amount_currency': 100.0,
            'foreign_currency_id': self.usd.id})
        with Form(statement_line,
                  view='account_reconcile_oca.bank_statement_line_form_reconcile_view') as form:
            form.add_account_move_line_id = self.receivable_line(invoice)
        statement_line.reconcile_bank_line()
        self.assertEqual(self.pnl(), -300.0)
        self.assertEqual(self.pnl(date_from='2026-01-01'), -100.0)
        self.assert_settled(self.account('120'), self.customer)

    def test_stale_draft_refused(self):
        self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        run = self.valuation()
        run.action_tr_create_entry()
        self.assertEqual(run.move_id.state, 'draft')
        self.assertEqual(run.state, 'draft')
        self.invoice(self.customer, self.usd, 10.0, '2025-12-20')
        with self.assertRaises(UserError):
            run.action_tr_post()
        with self.assertRaises(UserError):
            run.move_id.action_post()
        run.action_tr_discard_entry()
        self.assertFalse(run.move_id)
        run.action_tr_compute()
        self.assert_line(self.line_of(run, '120', self.usd), 110.0, 3300.0, 32.0, 3520.0, 220.0)
        # posting the draft from the entry itself posts the run
        run.action_tr_create_entry()
        run.move_id.action_post()
        self.assertEqual(run.state, 'posted')
        with self.assertRaises(UserError):
            run.unlink()

    def test_company_apart(self):
        """Each company values its own balances and sees only its own runs."""
        other = self.other
        self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        accountant_env = self.env
        self.env = self.env(user=SUPERUSER_ID, context=dict(
            self.env.context, allowed_company_ids=[other.id, self.company.id]))
        self.invoice(self.customer, self.usd, 500.0, '2025-12-01', company=other)
        other_run = self.valuation(company=other)
        self.assertEqual(other_run.line_ids.mapped('company_id'), other)
        self.assert_line(self.line_of(other_run, '120', self.usd), 500.0, 15000.0, 32.0,
                         16000.0, 1000.0)
        self.env = accountant_env
        run = self.valuation()
        self.assertEqual(run.line_ids.mapped('company_id'), self.company)
        self.assert_line(self.line_of(run, '120', self.usd), 100.0, 3000.0, 32.0, 3200.0, 200.0)
        self.assertEqual(self.env['complete.tr.revaluation'].search([]), run)
        with self.assertRaises(AccessError):
            other_run.with_env(self.env).read(['date'])

    # -- review 3: guards ---------------------------------------------------------------------

    def check_edited_draft(self, edit, both_sides=False):
        """The draft entry edited by ``edit(move, run)`` is not posted, the run stays a draft,
        and the draft made again is posted as computed. ``both_sides``: 100 USD at 30 and 100
        USD at 33 valued at 32 (120 +200 and -100, 646 -200, 656 +100)."""
        self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        if both_sides:
            self.set_rate(self.usd, '2025-12-05', 33.0, self.company)
            self.invoice(self.customer, self.usd, 100.0, '2025-12-05')
        made = [('120', -100.0), ('120', 200.0), ('646', -200.0), ('656', 100.0)] \
            if both_sides else [('120', 200.0), ('646', -200.0)]
        run = self.valuation()
        run.action_tr_create_entry()
        self.assertEqual(self.lines_of(run.move_id), made)
        edit(run.move_id, run)
        with self.assertRaisesRegex(UserError, 'is not the one the run made'):
            run.move_id.action_post()
        self.assertEqual((run.state, run.move_id.state), ('draft', 'draft'))
        run.action_tr_discard_entry()
        move = self.post(run)
        self.assertEqual(move.date.isoformat(), END)
        self.assertEqual(self.lines_of(move), made)
        self.assertEqual(self.receivable_line(move).partner_id, self.customer)
        self.assertEqual(self.receivable_line(move).currency_id, self.usd)

    def update_lines(self, move, *changes):
        """Change the draft's lines in one write: (account prefix, balance or None, values)."""
        commands = []
        for prefix, balance, values in changes:
            line = move.line_ids.filtered(lambda ml, prefix=prefix, balance=balance: (
                ml.account_id.code.startswith(prefix)
                and (balance is None or round(ml.balance, 2) == balance)))[:1]
            self.assertTrue(line, prefix)
            commands.append(Command.unlink(line.id) if values is None
                            else Command.update(line.id, values))
        move.write({'line_ids': commands})

    def test_edited_draft_balance_refused(self):
        """120 and 646 both raised by 50: balanced, yet not what the run computed."""
        self.check_edited_draft(lambda move, run: self.update_lines(
            move, ('120', None, {'balance': 250.0}), ('646', None, {'balance': -250.0})))

    def test_edited_draft_amount_currency_refused(self):
        self.check_edited_draft(lambda move, run: self.update_lines(
            move, ('120', None, {'amount_currency': 10.0, 'balance': 200.0})))

    def test_edited_draft_added_lines_refused(self):
        self.check_edited_draft(lambda move, run: move.write({'line_ids': [
            Command.create({'name': 'added', 'account_id': self.account(prefix).id,
                            'currency_id': self.usd.id, 'amount_currency': 0.0,
                            'balance': balance})
            for prefix, balance in (('646', -10.0), ('656', 10.0))]}))

    def test_edited_draft_deleted_lines_refused(self):
        """The second invoice's -100 and its 656 deleted: balanced, the first's +200 kept."""
        self.check_edited_draft(lambda move, run: self.update_lines(
            move, ('120', -100.0, None), ('656', 100.0, None)), both_sides=True)

    def test_edited_draft_journal_refused(self):
        other = self.env['account.journal'].sudo().create({
            'name': 'Değerleme 2', 'code': 'DGR2', 'type': 'general',
            'company_id': self.company.id})
        self.check_edited_draft(lambda move, run: move.write({'journal_id': other.id}))

    def test_edited_draft_share_refused(self):
        """A share of the draft deleted (the lines unchanged): the later payment would come out
        wrong, so the draft is refused."""
        self.check_edited_draft(lambda move, run: self.env['complete.tr.revaluation.share']
                                .sudo().search([('run_id', '=', run.id)])[:1].unlink(),
                                both_sides=True)

    def test_edited_draft_date_refused(self):
        """Moved from 31 December to 15 January, the gain would land in January."""
        self.check_edited_draft(lambda move, run: move.write({'date': '2026-01-15'}))

    def test_edited_draft_account_refused(self):
        """The 120 line moved to 320 would value a payable."""
        self.check_edited_draft(lambda move, run: self.receivable_line(move).write(
            {'account_id': self.account('320').id}))

    def test_edited_draft_partner_refused(self):
        self.check_edited_draft(lambda move, run: self.receivable_line(move).write(
            {'partner_id': self.supplier.id}))

    def test_edited_draft_currency_refused(self):
        self.check_edited_draft(lambda move, run: self.receivable_line(move).write(
            {'currency_id': self.eur.id, 'amount_currency': 0.0, 'balance': 200.0}))

    def test_edited_draft_gain_account_refused(self):
        self.check_edited_draft(lambda move, run: move.line_ids.filtered(
            lambda ml: ml.account_id == self.account('646')).write(
            {'account_id': self.account('649').id}))

    def test_edited_draft_gain_to_loss_refused(self):
        self.check_edited_draft(lambda move, run: move.line_ids.filtered(
            lambda ml: ml.account_id == self.account('646')).write(
            {'account_id': self.account('656').id}))

    def posted_run(self):
        self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        run = self.valuation()
        self.post(run)
        return run

    def test_posted_run_kept_on_the_server(self):
        """A posted run's date, journal, entry and status are not written through the
        server; its reversal date is."""
        run = self.posted_run()
        for values in ({'date': '2026-01-15'}, {'journal_id': self.general.id},
                       {'move_id': False}, {'state': 'draft'}):
            with self.subTest(run=values), self.assertRaises(UserError):
                run.write(values)
        self.assertEqual((run.state, run.date.isoformat()), ('posted', END))
        self.assertTrue(run.move_id)
        run.reversal_date = '2026-01-10'
        # a draft run's status is not written, nor a draft with an entry changed
        draft = self.valuation('2026-01-31')
        with self.assertRaises(UserError):
            draft.write({'state': 'posted'})
        draft.action_tr_create_entry()
        with self.assertRaises(UserError):
            draft.write({'date': '2026-01-30'})
        with self.assertRaises(UserError):
            draft.line_ids[:1].write({'book_balance': 0.0})

    def test_posted_lines_kept_on_the_server(self):
        """A posted run's lines are not written nor deleted through the server (deleting one
        would take its shares with it)."""
        run = self.posted_run()
        line = run.line_ids.filtered(lambda vl: vl.account_id == self.account('120'))
        for values in ({'amount_currency': 50.0}, {'book_balance': 1.0},
                       {'account_id': self.account('320').id},
                       {'partner_id': self.supplier.id}, {'currency_id': self.eur.id},
                       {'rate': 33.0}):
            with self.subTest(line=values), self.assertRaises(UserError):
                line.write(values)
        with self.assertRaises(UserError):
            line.unlink()
        self.assert_line(line, 100.0, 3000.0, 32.0, 3200.0, 200.0)
        self.assertEqual(line.account_id, self.account('120'))
        self.assertEqual(self.env['complete.tr.revaluation.share'].search_count(
            [('run_id', '=', run.id)]), 1)

    def test_post_needs_the_draft_entry(self):
        """Post does not make and post the entry in one call: it is reviewed first."""
        self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        run = self.valuation()
        with self.assertRaises(UserError):
            run.action_tr_post()
        self.assertFalse(run.move_id)
        self.assertEqual(run.state, 'draft')

    def test_reverse_needs_a_posted_run(self):
        self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        run = self.valuation()
        with self.assertRaises(UserError):
            run.action_tr_reverse()
        run.action_tr_create_entry()
        with self.assertRaises(UserError):
            run.action_tr_reverse()
        self.assertEqual((run.state, run.move_id.state), ('draft', 'draft'))

    def test_items_cancelling_out(self):
        """100 USD at 33 and 100 USD at 31 valued at 32: the group's difference is 0, yet each
        item is valued (-100 and +100), so the line is proposed and the entry books both."""
        self.set_rate(self.usd, '2025-12-05', 33.0, self.company)
        dear = self.invoice(self.customer, self.usd, 100.0, '2025-12-05')
        cheap = self.invoice(self.customer, self.usd, 100.0, '2025-12-10')
        run = self.valuation()
        self.assert_line(self.line_of(run, '120', self.usd), 200.0, 6400.0, 32.0, 6400.0, 0.0)
        self.assertEqual((run.total_gain, run.total_loss), (0.0, 0.0))
        run.action_tr_create_entry()
        self.assertEqual((run.total_gain, run.total_loss), (100.0, 100.0))
        move = self.post(run)
        self.assertEqual(self.lines_of(move), [
            ('120', -100.0), ('120', 100.0), ('646', -100.0), ('656', 100.0)])
        self.pay(dear | cheap, '2026-01-15', 200.0)
        # 100 on the dear one (carried at 32), 200 less the 100 taken back on the cheap one
        self.assertEqual(self.balance(self.account('646')), -300.0)
        self.assertEqual(self.balance(self.account('656')), 100.0)
        self.assert_settled(self.account('120'), self.customer)

    def test_view_icons(self):
        """The views name their icons as Odoo 20.0 does, not after Font Awesome."""
        data = self.env['ir.model.data'].sudo().search([
            ('module', '=', 'complete_l10n_tr_revaluation'), ('model', '=', 'ir.ui.view')])
        icons = []
        for view in self.env['ir.ui.view'].sudo().browse(data.mapped('res_id')):
            icons += etree.fromstring(view.arch_db).xpath('//@icon')
        self.assertEqual(sorted(icons), ['book', 'swap_horiz'])

    # -- review 3: exact amounts --------------------------------------------------------------

    def test_payable_partly_paid_before_valuation(self):
        """100 EUR billed at 35, 40 paid at 35.5 (a loss of 20), the 60 left valued at 36 (a
        loss of 60) and paid at 37 (a loss of 60 more): the payable's sign throughout."""
        self.company.sudo().tr_reval_prefixes = '320'
        bill = self.invoice(self.supplier, self.eur, 100.0, '2025-12-01', 'in_invoice')
        payable, gain, loss = self.account('320'), self.account('646'), self.account('656')
        self.pay(bill, '2025-12-10', 40.0)
        self.assertEqual((self.balance(gain), self.balance(loss)), (0.0, 20.0))
        run = self.valuation()
        self.assert_line(self.line_of(run, '320', self.eur, self.supplier),
                         -60.0, -2100.0, 36.0, -2160.0, -60.0)
        move = self.post(run)
        self.assertEqual(self.lines_of(move), [('320', -60.0), ('656', 60.0)])
        self.assertEqual((self.balance(gain), self.balance(loss)), (0.0, 80.0))
        self.assertAlmostEqual(self.balance(payable, self.supplier), -2160.0, places=2)
        self.pay(bill, '2026-01-15', 60.0)
        self.assertEqual((self.balance(gain), self.balance(loss)), (0.0, 140.0))
        self.assertEqual(self.pnl(date_from='2026-01-01'), 60.0)
        self.assert_settled(payable, self.supplier)

    def test_currency_quoted_for_100_units(self):
        """JPY is quoted for 100 yen in the TCMB bulletin: 21.50 for 100 is 0.215 a yen."""
        jpy = self.env.ref('base.JPY').sudo()
        jpy.active = True
        self.set_rate(jpy, '2025-12-01', 0.20, self.company)
        self.set_rate(jpy, '2026-01-15', 0.22, self.company)
        self.env['l10n.tr.tcmb.bulletin'].sudo().search([('date', '=', END)]).write({
            'rate_ids': [Command.create({
                'currency_id': jpy.id, 'unit': 100, 'forex_buying': 21.50,
                'forex_selling': 21.65, 'banknote_buying': 21.30, 'banknote_selling': 21.90})]})
        invoice = self.invoice(self.customer, jpy, 10000.0, '2025-12-01')
        run = self.valuation()
        line = self.line_of(run, '120', jpy)
        self.assert_line(line, 10000.0, 2000.0, 0.215, 2150.0, 150.0)
        self.assertIn('0.2150', line._tr_label())
        self.post(run)
        self.assertEqual(self.balance(self.account('646')), -150.0)
        self.pay(invoice, '2026-01-15', 10000.0)
        # 10000 x (0.22 - 0.215) in January
        self.assertEqual(self.pnl(date_to=END), -150.0)
        self.assertEqual(self.pnl(date_from='2026-01-01'), -50.0)
        self.assert_settled(self.account('120'), self.customer)

    def test_reversal_gives_back_the_earlier_share(self):
        """Valued at 32 (+200), at 31 a month later (-100, using up 100 of the first run's open
        200); reversing the second run opens the 200 again, so a payment at 33 shows 100."""
        self.company.sudo().tr_reval_prefixes = '120'
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        first = self.valuation()
        self.post(first)
        share = self.env['complete.tr.revaluation.share'].sudo().search(
            [('run_id', '=', first.id)])
        later = self.valuation('2026-01-31')
        self.post(later)
        self.assertEqual(share.amount_open, 100.0)
        later.action_tr_reverse()
        self.assertEqual(later.state, 'reversed')
        self.assertEqual(share.amount_open, 200.0)
        self.assertEqual((self.balance(self.account('646')), self.balance(self.account('656'))),
                         (-200.0, 0.0))
        self.assertAlmostEqual(self.balance(self.account('120'), self.customer), 3200.0,
                               places=2)
        self.pay(invoice, '2026-02-10', 100.0)
        self.assertEqual((self.balance(self.account('646')), self.balance(self.account('656'))),
                         (-300.0, 0.0))
        self.assertEqual(self.pnl(date_from='2026-02-01'), -100.0)
        self.assert_settled(self.account('120'), self.customer)

    def test_refusals_named_in_the_design(self):
        """A run before a posted later run, a valued invoice reset to draft, a correction
        reversed or reset by hand: each refused."""
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        later = self.valuation('2026-01-31')
        self.post(later)
        earlier = self.env['complete.tr.revaluation'].create({'date': END})
        with self.assertRaisesRegex(UserError, 'dated after'):
            earlier.action_tr_compute()
        self.assertFalse(earlier.line_ids)
        with self.assertRaisesRegex(UserError, 'is valued by the currency valuation'):
            invoice.button_draft()
        self.assertEqual(invoice.state, 'posted')
        self.pay(invoice, '2026-02-10', 100.0)
        correction = later.correction_move_ids
        self.assertEqual(len(correction), 1)
        with self.assertRaisesRegex(UserError, 'undoing that reconciliation'):
            correction._reverse_moves([{'date': '2026-02-28'}], cancel=True)
        with self.assertRaisesRegex(UserError, 'not reset to draft'):
            correction.button_draft()
        self.assertEqual(correction.state, 'posted')
        self.assertFalse(correction.reversal_move_ids)

    def test_correction_with_the_company_accounts_emptied(self):
        """The company's 646 and 656 emptied after posting: a payment at the invoice's rate
        (no Community exchange difference) is corrected on the run's 646 and 656."""
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        run = self.valuation()
        self.post(run)
        gain, loss = self.account('646'), self.account('656')
        self.assertEqual((run.gain_account_id, run.loss_account_id), (gain, loss))
        self.company.sudo().write({'income_currency_exchange_account_id': False,
                                   'expense_currency_exchange_account_id': False})
        self.pay(invoice, '2025-12-20', 100.0)
        correction = run.correction_move_ids
        self.assertEqual(len(correction), 1)
        # dated at the end of the settlement's month, as the Community's exchange difference
        self.assertEqual(correction.date.isoformat(), END)
        # the 200 taken back from 120 goes by side: a debit, so to the loss account
        self.assertRecordValues(correction.line_ids.sorted('balance'), [
            {'account_id': self.account('120').id, 'partner_id': self.customer.id,
             'currency_id': self.usd.id, 'amount_currency': 0.0, 'balance': -200.0},
            {'account_id': loss.id, 'partner_id': False, 'currency_id': self.usd.id,
             'amount_currency': 0.0, 'balance': 200.0}])
        self.assertEqual((self.balance(gain), self.balance(loss)), (-200.0, 200.0))
        self.assertEqual(self.pnl(date_to=END), 0.0)
        self.assert_settled(self.account('120'), self.customer)

    # -- review 3, second pass ----------------------------------------------------------------

    def test_context_keys_unlock_nothing(self):
        """The context keys of the module's own code, sent by a user, unlock no guard and
        change no result: they count only when the module's code runs as superuser."""
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        run = self.valuation()
        self.post(run)
        with self.assertRaises(UserError):
            run.with_context(tr_reval_run_write=True).write({'state': 'draft'})
        with self.assertRaises(UserError):
            run.line_ids.with_context(tr_reval_run_write=True).write({'book_balance': 0.0})
        self.assertEqual(run.state, 'posted')
        keys = {'tr_reval_reversing': True, 'tr_reval_internal': True,
                'tr_reval_at_posting': True}
        # a payment made with the keys is corrected as any other
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoice.ids, **keys).create({
                'payment_date': '2026-01-15', 'amount': 100.0, 'group_payment': True,
                'currency_id': self.usd.id, 'journal_id': self.bank_journal.id})
        payment = wizard._create_payments()
        correction = run.correction_move_ids
        self.assertEqual(len(correction), 1)
        self.assertFalse(correction.tr_reval_at_posting)
        self.assertEqual(self.pnl(date_from='2026-01-01'), -100.0)
        with self.assertRaisesRegex(UserError, 'undoing that reconciliation'):
            correction.with_context(**keys)._reverse_moves([{'date': '2026-01-31'}], cancel=True)
        # undone with the keys: the correction is reversed and the valuation matched again
        payment.move_id.line_ids.filtered(
            lambda ml: ml.account_id == self.account('120')).with_context(
            **keys).remove_move_reconcile()
        self.assertEqual(len(correction.reversal_move_ids), 1)
        self.assertEqual(self.pnl(), -200.0)
        line = self.receivable_line(invoice)
        self.assertAlmostEqual(line.amount_residual, 3000.0, places=2)
        # nothing is settled now: the run reverses, its status written by its own action
        run.action_tr_reverse()
        self.assertEqual(run.state, 'reversed')
        self.assertEqual(self.pnl(), 0.0)

    def test_post_of_a_posted_or_reversed_run(self):
        self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        run = self.valuation()
        self.post(run)
        with self.assertRaisesRegex(UserError, 'is already posted'):
            run.action_tr_post()
        run.action_tr_reverse()
        with self.assertRaisesRegex(UserError, 'is reversed'):
            run.action_tr_post()

    def test_run_journal_is_general(self):
        run = self.env['complete.tr.revaluation'].create({'date': END})
        self.assertEqual(run.journal_id, self.company.currency_exchange_journal_id)
        with self.assertRaises(ValidationError):
            run.journal_id = self.bank_journal
        with self.assertRaises(ValidationError):
            self.env['complete.tr.revaluation'].create(
                {'date': END, 'journal_id': self.bank_journal.id})
        run.journal_id = self.general
        self.assertEqual(run.journal_id, self.general)
