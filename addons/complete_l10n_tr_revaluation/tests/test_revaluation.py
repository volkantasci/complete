# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The valuation of foreign-currency balances on a lira company with the Community chart ``tr``.

The rates are TCMB bulletin records made in the test (never read from the network); the
Community's own rates (``res.currency.rate``) give the rates of the invoices and payments."""
from datetime import timedelta

from odoo import SUPERUSER_ID, Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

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
                'payment_date': day, 'amount': amount,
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
        exchange = self.env['account.move'].search([
            ('company_id', '=', self.company.id), ('state', '=', 'posted'),
            ('journal_id', '=', self.company.currency_exchange_journal_id.id),
            ('tr_revaluation_id', '=', False)])
        self.assertEqual(round(sum(exchange.line_ids.filtered(
            lambda ml: ml.account_id == gain).mapped('balance')), 2), -100.0)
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
        self.pay(bill, '2026-01-15', 100.0)
        self.assertEqual(self.balance(loss), 200.0)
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
        self.assertEqual(self.balance(gain) + self.balance(self.account('656')), -100.0)
        self.assertAlmostEqual(self.balance(self.account('120'), self.customer), 3100.0, places=2)
        # the earlier run is reversed only after the later one
        first = self.env['complete.tr.revaluation'].search(
            [('date', '=', END), ('company_id', '=', self.company.id)])
        with self.assertRaises(UserError):
            first.action_tr_reverse()
        self.pay(invoice, '2026-02-10', 100.0)
        self.assertEqual(self.balance(gain) + self.balance(self.account('656')), -300.0)
        self.assert_settled(self.account('120'), self.customer)

    def test_items_on_both_sides_of_the_rate(self):
        """Two invoices at 30 and 33 valued at 32: +200 and -100, each matched to its invoice."""
        first = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        self.set_rate(self.usd, '2025-12-05', 33.0, self.company)
        second = self.invoice(self.customer, self.usd, 100.0, '2025-12-05')
        run = self.valuation()
        self.assert_line(self.line_of(run, '120', self.usd), 200.0, 6300.0, 32.0, 6400.0, 100.0)
        move = self.post(run)
        valued = move.line_ids.filtered(lambda ml: ml.account_id == self.account('120'))
        self.assertEqual(sorted(valued.mapped('balance')), [-100.0, 200.0])
        receivable = self.account('120')
        line = second.line_ids.filtered(lambda ml: ml.account_id == receivable)
        self.assertAlmostEqual(line.amount_residual, 3200.0, places=2)
        # each paid at 33: 100 more on the first, nothing on the second
        self.pay(second, '2026-01-15', 100.0)
        self.pay(first, '2026-01-15', 100.0)
        self.assertEqual(self.balance(self.account('646')) + self.balance(self.account('656')),
                         -300.0)
        self.assert_settled(receivable, self.customer)

    def test_advances_left_out_by_default(self):
        advance_given, advance_taken = self.account('159'), self.account('340')
        bank = self.account('102')
        self.entry('2025-12-01', (advance_given, 3000.0, self.usd, 100.0, self.supplier),
                   (bank, -3000.0, self.try_currency, -3000.0))
        self.entry('2025-12-01', (advance_taken, -3500.0, self.eur, -100.0, self.customer),
                   (bank, 3500.0, self.try_currency, 3500.0))
        run = self.valuation()
        self.assertFalse(run.line_ids)
        self.company.sudo().tr_reval_prefixes += ',159,340'
        run = self.valuation()
        self.assert_line(self.line_of(run, '159'), 100.0, 3000.0, 32.0, 3200.0, 200.0)
        self.assert_line(self.line_of(run, '340'), -100.0, -3500.0, 36.0, -3600.0, -100.0)

    def test_settled_after_the_date_refused(self):
        invoice = self.invoice(self.customer, self.usd, 100.0, '2025-12-01')
        self.pay(invoice, '2026-01-15', 100.0)
        run = self.env['complete.tr.revaluation'].create({'date': END})
        with self.assertRaises(UserError):
            run.action_tr_compute()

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
