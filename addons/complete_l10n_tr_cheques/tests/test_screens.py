# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Screenshots of the cheque and note portfolio, taken on demand (not part of the normal run).

Skipped unless ``TR2_SCREENS`` is set. Run as the administrator on a database with the demo data,
``l10n_tr`` and ``web_enterprise`` (for the dark scheme), in the Turkish demo company, with the
screenshots folder mounted::

    ... run --rm -e TR2_SCREENS=1 -v ./.cache/tr2/cheques:/mnt/shots odoo odoo -d <db>
        -i l10n_tr,web_enterprise,complete_l10n_tr_cheques
        --test-tags complete_l10n_tr_cheques_screens --screenshots /mnt/shots --stop-after-init

The documents are made on the demo company's partners inside the test's transaction, which is
never committed. Screens: 32 a receiving bordro with two cheques, 33 the portfolio grouped by
state.
"""
import base64
import os
import pathlib
import unittest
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


@tagged('-standard', 'complete_l10n_tr_cheques_screens', 'post_install', '-at_install')
class TestTrChequeScreens(HttpCase):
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
        cls.company._tr_chq_setup()
        env = cls.env(context=dict(cls.env.context, allowed_company_ids=cls.company.ids))
        partners = env['res.partner'].search(
            [('company_id', 'in', (False, cls.company.id)), ('is_company', '=', True),
             ('id', '!=', cls.company.partner_id.id)], limit=3)
        customer, other, supplier = (list(partners) * 3)[:3]
        bank = env['account.journal'].search(
            [('company_id', '=', cls.company.id), ('type', '=', 'bank')], limit=1)
        today = fields.Date.today()
        Document = env['complete.tr.cheque']
        Bordro = env['complete.tr.cheque.bordro']

        def document(number, amount, days, **values):
            return Document.create({
                'name': number, 'amount': amount, 'company_id': cls.company.id,
                'due_date': fields.Date.add(today, days=days), 'issue_date': today,
                'drawer': values.pop('drawer', customer.name), 'bank_name': 'Ziraat Bankası',
                'bank_branch': 'Konak', **values})

        def bordro(operation, documents, **values):
            record = Bordro.create({
                'operation': operation, 'company_id': cls.company.id, 'date': today,
                'document_ids': [Command.set(documents.ids)], **values})
            record.action_tr_post()
            return record

        cls.bordro = bordro('receive', document('0012345', 15000.0, 30)
                            | document('0012346', 27500.0, 75), partner_id=customer.id)
        later = document('0045001', 8200.0, 45, drawer=other.name) \
            | document('0045002', 12000.0, 60, drawer=other.name)
        bordro('receive', later, partner_id=other.id)
        bordro('send_collection', later[0], journal_id=bank.id)
        note = document('S-2026-07', 6400.0, 90, kind='note', payment_place='İzmir',
                        bank_name=False, bank_branch=False)
        bordro('receive', note, partner_id=customer.id)
        bordro('endorse', later[1], partner_id=supplier.id)
        own = document('OC-0001', 9900.0, 40, direction='issued', drawer=cls.company.name)
        bordro('give', own, partner_id=supplier.id)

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

    def test_32_bordro(self):
        self.shoot(f'/odoo/action-complete_l10n_tr_cheques.tr_bordro_action/{self.bordro.id}',
                   '.o_form_view .o_field_many2many .o_data_row', '32-bordro')

    def test_33_portfolio(self):
        self.shoot('/odoo/action-complete_l10n_tr_cheques.tr_cheque_action',
                   '.o_list_view .o_group_header', '33-portfolio')
