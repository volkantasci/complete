# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Screenshots of the TCMB rates, taken on demand (not part of the normal run).

Skipped unless ``TR2_SCREENS`` is set. Run as the administrator on a database with the demo data,
``l10n_tr`` and ``web_enterprise`` (for the dark scheme), in the Turkish demo company, with the
screenshots folder mounted::

    ... run --rm -e TR2_SCREENS=1 -v ./.cache/tr2/rates:/mnt/shots odoo odoo -d <db>
        -i l10n_tr,web_enterprise,complete_l10n_tr_rates
        --test-tags complete_l10n_tr_rates_screens --screenshots /mnt/shots --stop-after-init

The recorded bulletins of tests/data (20 to 25 November 2026) are loaded through the TCMB provider
with the HTTP fetch patched, inside the test's transaction, which is never committed. Screen: 30
the TCMB rates list.
"""
import base64
import os
import pathlib
import unittest
from datetime import date
from unittest import mock

import odoo
from odoo.tests import HttpCase, tagged
from odoo.tests.common import ChromeBrowser

from .test_tcmb_provider import tr_load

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


@tagged('-standard', 'complete_l10n_tr_rates_screens', 'post_install', '-at_install')
class TestTrRatesScreens(HttpCase):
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
        currencies = cls.env['res.currency'].with_context(active_test=False).search(
            [('name', 'in', ('USD', 'EUR', 'JPY'))])
        currencies.active = True
        Provider = cls.env['res.currency.rate.provider'].with_context(active_test=False)
        provider = Provider.search([('company_id', '=', cls.company.id),
                                    ('service', '=', 'TR_TCMB')]) or Provider.create({
                                        'company_id': cls.company.id, 'service': 'TR_TCMB',
                                        'currency_ids': [(6, 0, currencies.ids)]})
        tr_load(provider, date(2026, 11, 20), date(2026, 11, 25))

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

    def test_30_tcmb_rates(self):
        self.shoot('/odoo/action-complete_l10n_tr_rates.tr_tcmb_rate_action',
                   '.o_list_view .o_data_row', '30-tcmb-rates')
