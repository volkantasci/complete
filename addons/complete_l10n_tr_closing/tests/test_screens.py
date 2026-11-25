# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Screenshots of the Turkish year-end closing, taken on demand (not part of the normal run).

Skipped unless ``TR1_SCREENS`` is set. Run as the administrator on a database with the demo data,
``l10n_tr`` and ``web_enterprise`` (for the dark scheme), in the Turkish demo company, with the
screenshots folder mounted::

    ... run --rm -e TR1_SCREENS=1 -v ./.cache/tr1/closing:/mnt/shots odoo odoo -d <db>
        -i l10n_tr,web_enterprise,complete_l10n_tr_closing
        --test-tags complete_l10n_tr_closing_screens --screenshots /mnt/shots --stop-after-init

The steps run on the demo data inside the test's transaction, which is never committed. Screens:
20 the closing of the current year with its steps, 21 a generated draft entry for review, 22 the
cost reflection rules.
"""
import base64
import os
import pathlib
import unittest
from unittest import mock

import odoo
from odoo import fields
from odoo.tests import HttpCase, tagged
from odoo.tests.common import ChromeBrowser

FLAG = 'TR1_SCREENS'
MARK = 'tr1-shot '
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


@tagged('-standard', 'complete_l10n_tr_closing_screens', 'post_install', '-at_install')
class TestTrClosingScreens(HttpCase):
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
                         # the full accounting features (journal items, the Accounting menu)
                         'group_ids': [(4, cls.env.ref('account.group_account_manager').id),
                                       (4, cls.env.ref('account.group_account_user').id)]})
        cls.has_theme = 'color_scheme' in cls.env['res.users.settings']._fields
        year = fields.Date.today().year
        Closing = cls.env['account.fiscalyear.closing'].with_company(cls.company)
        Closing.search([('company_id', '=', cls.company.id), ('year', '=', year)]).unlink()
        cls.closing = Closing._tr_open_year(year, cls.company)
        cls.closing.write({'check_draft_moves': False, 'tr_tax_provision': 0.0})
        steps = cls.closing.move_config_ids.sorted('sequence')
        for step in steps.filtered(lambda s: s.tr_step in ('reflect', 'result')):
            step.action_tr_generate()
            if step.tr_state == 'draft':
                step.action_tr_post()
        cls.tax_step = steps.filtered(lambda s: s.tr_step == 'tax')
        cls.closing.tr_tax_provision = round(
            max(-sum(cls.closing._tr_of(cls.closing._tr_period_balances(), '690').values()), 0)
            * 0.25, 2)
        cls.tax_step.action_tr_generate()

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

    def test_20_closing_steps(self):
        self.shoot(f'/odoo/action-complete_l10n_tr_closing.tr_closing_action/{self.closing.id}',
                   '.o_form_view .o_field_one2many .o_data_row', '20-closing-steps')

    def test_21_draft_entry(self):
        self.assertEqual(self.tax_step.tr_state, 'draft')
        self.shoot(f'/odoo/action-account.action_move_journal_line/{self.tax_step.move_id.id}',
                   '.o_form_view .o_field_one2many .o_data_row', '21-draft-entry')

    def test_22_reflection_rules(self):
        self.shoot('/odoo/action-complete_l10n_tr_closing.tr_reflection_rule_action',
                   '.o_list_view .o_data_row', '22-reflection-rules')
