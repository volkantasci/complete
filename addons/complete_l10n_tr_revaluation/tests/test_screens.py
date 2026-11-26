# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Screenshots of the Turkish currency valuation, taken on demand (not part of the normal run).

Skipped unless ``TR2_SCREENS`` is set. Run as the administrator on a database with the demo data,
``l10n_tr`` and ``web_enterprise`` (for the dark scheme), in the Turkish demo company, with the
screenshots folder mounted::

    ... run --rm -e TR2_SCREENS=1 -v ./.cache/tr2/revaluation:/mnt/shots odoo odoo -d <db>
        -i l10n_tr,web_enterprise,complete_l10n_tr_revaluation
        --test-tags complete_l10n_tr_revaluation_screens --screenshots /mnt/shots
        --stop-after-init

The bulletin, a USD invoice and a EUR vendor bill are made inside the test's transaction, which
is never committed. Screen: 31 a valuation run in draft with its lines.
"""
import base64
import os
import pathlib
import unittest
from datetime import timedelta
from unittest import mock

import odoo
from odoo import Command, fields
from odoo.tests import HttpCase, tagged
from odoo.tests.common import ChromeBrowser

FLAG = 'TR2_SCREENS'
MARK = 'tr2-shot '
WAIT_THEN_SHOOT = """
(async () => {
    const pause = (ms) => new Promise((done) => setTimeout(done, ms));
    for (let i = 0; i < 300 && !document.querySelector(%(selector)r); i++) {
        await pause(100);
    }
    await pause(2000);
    console.log(%(mark)r);
    await pause(2500);
    console.log('test successful');
})();
"""


@tagged('-standard', 'complete_l10n_tr_revaluation_screens', 'post_install', '-at_install')
class TestTrRevaluationScreens(HttpCase):
    browser_size = '1600x900'

    @classmethod
    def setUpClass(cls):
        if not os.environ.get(FLAG):
            raise unittest.SkipTest(f'the screenshots are taken only with {FLAG} set')
        super().setUpClass()
        cls.company = cls.env.ref('base.demo_company_tr')
        cls.admin = cls.env.ref('base.user_admin')
        cls.admin.write({'company_id': cls.company.id,
                         'company_ids': [(4, cls.company.id)], 'tour_enabled': False,
                         'group_ids': [(4, cls.env.ref('account.group_account_manager').id),
                                       (4, cls.env.ref('account.group_account_user').id)]})
        cls.has_theme = 'color_scheme' in cls.env['res.users.settings']._fields
        env = cls.env(context=dict(cls.env.context, allowed_company_ids=[cls.company.id]))
        usd, eur = env.ref('base.USD'), env.ref('base.EUR')
        (usd | eur).active = True
        today = fields.Date.today()
        start = today - timedelta(days=20)
        for currency, liras in ((usd, 30.0), (eur, 35.0)):
            env['res.currency.rate'].create({
                'name': start, 'currency_id': currency.id, 'company_id': cls.company.id,
                'rate': 1.0 / liras})
        env['l10n.tr.tcmb.bulletin'].search([('date', '=', today)]).unlink()
        env['l10n.tr.tcmb.bulletin'].create({
            'date': today, 'bulletin_number': 'demo',
            'rate_ids': [Command.create({
                'currency_id': currency.id, 'unit': 1, 'forex_buying': forex,
                'forex_selling': forex + 0.1, 'banknote_buying': banknote,
                'banknote_selling': banknote + 0.2})
                for currency, forex, banknote in ((usd, 32.4512, 32.3801),
                                                  (eur, 36.2045, 36.1320))]})
        partners = env['res.partner'].search(
            [('company_id', 'in', (False, cls.company.id))], limit=2)
        for partner, currency, move_type, amount in (
                (partners[0], usd, 'out_invoice', 1250.0),
                (partners[-1], eur, 'in_invoice', 840.0)):
            move = env['account.move'].with_company(cls.company).create({
                'move_type': move_type, 'partner_id': partner.id, 'invoice_date': start,
                'date': start, 'currency_id': currency.id,
                'invoice_line_ids': [Command.create({
                    'name': 'Demo', 'quantity': 1, 'price_unit': amount,
                    'tax_ids': [Command.clear()]})]})
            move.action_post()
        cls.run_record = env['complete.tr.revaluation'].with_company(cls.company).create(
            {'date': today, 'company_id': cls.company.id})
        cls.run_record.action_tr_compute()

    def shoot(self, url, selector, stem):
        folder = pathlib.Path(odoo.tools.config['screenshots'])
        folder.mkdir(parents=True, exist_ok=True)
        original = ChromeBrowser._handle_console
        settings = self.env['res.users.settings']._find_or_create_for_user(self.admin)
        for scheme in ('light', 'dark'):
            if scheme == 'dark' and not self.has_theme:
                continue
            if self.has_theme:
                settings.color_scheme = scheme
            name = stem + ('-dark' if scheme == 'dark' else '') + '.png'

            def handle(browser, type=None, args=None, name=name, **kw):  # noqa: A002
                text = str(browser._from_remoteobject(args[0])) if args else ''
                if text.startswith(MARK):
                    future = browser._websocket_send('Page.captureScreenshot', with_future=True)

                    def save(done, target=folder / name):
                        target.write_bytes(base64.b64decode(done.result(timeout=0)['data']))

                    future.add_done_callback(save)
                return original(browser, type=type, args=args, **kw)

            with mock.patch.object(ChromeBrowser, '_handle_console', handle):
                self.browser_js(
                    url, WAIT_THEN_SHOOT % {'selector': selector, 'mark': MARK + name},
                    login='admin', timeout=120,
                    cookies={'cids': str(self.company.id), 'color_scheme': scheme})
            self.assertTrue((folder / name).exists(), name)

    def test_31_valuation_draft(self):
        self.assertEqual(self.run_record.state, 'draft')
        self.assertTrue(self.run_record.line_ids)
        self.shoot(
            f'/odoo/action-complete_l10n_tr_revaluation.tr_reval_action/{self.run_record.id}',
            '.o_form_view .o_field_one2many .o_data_row', '31-valuation-draft')
