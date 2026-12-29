# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for the Bills To Receive / Billed Not Received lists, menus,
purchase accrual settings block and at-date pivot aggregates.
"""

from __future__ import annotations

import ast
from datetime import timedelta
from pathlib import Path

from lxml import etree
from odoo import Command, fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.tests import HttpCase, new_test_user, tagged


def _po_unquote(line):
    body = line.strip()[1:-1]
    return body.replace("\\n", "\n").replace('\\"', '"').replace("\\\\", "\\")


def _po_entries(path):
    entries = {}
    state = None
    pending_msgid = None
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line.startswith("msgid "):
            state = "msgid"
            pending_msgid = _po_unquote(line[6:])
        elif line.startswith("msgstr ") and pending_msgid is not None:
            entries[pending_msgid] = _po_unquote(line[7:])
            pending_msgid = None
        elif line.startswith('"'):
            value = _po_unquote(line)
            if state == "msgid" and pending_msgid is not None:
                pending_msgid += value
            elif state == "msgstr" and entries:
                last = list(entries)[-1]
                entries[last] += value
    return entries


@tagged('post_install', '-at_install')
class TestPurchaseAccrualLists(AccountTestInvoicingCommon):
    _test_user_groups = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.product = cls._create_product(
            name='Purchase Accrual List Product',
            type='service',
            purchase_method='receive',
            list_price=100.0,
            standard_price=60.0,
            supplier_taxes_id=[Command.clear()],
        )
        cls.accountant = new_test_user(
            cls.env,
            login='pa_list_accountant',
            groups='base.group_user,account.group_account_user,purchase.group_purchase_user',
            company_id=cls.company.id,
            company_ids=[Command.set([cls.company.id])],
        )

    def _create_order(self, qty=10.0, price_unit=100.0):
        order = self.env['purchase.order'].create({
            'partner_id': self.partner_a.id,
            'order_line': [Command.create({
                'name': self.product.name,
                'product_id': self.product.id,
                'product_qty': qty,
                'uom_id': self.product.uom_id.id,
                'price_unit': price_unit,
                'tax_ids': [Command.clear()],
            })],
        })
        order.button_confirm()
        return order

    def _bill_and_post(self, order, quantity):
        order.order_line.qty_received = quantity
        action = order.action_create_invoice()
        bill = self.env['account.move'].browse(action['res_id'])
        bill.invoice_date = fields.Date.context_today(order)
        bill.action_post()
        return bill

    def test_01_list_search_and_pivot_views_use_accrual_list_widget(self):
        Model = self.env['purchase.order.line']
        list_view = self.env.ref(
            'complete_purchase_accountant.view_purchase_order_line_list_accrual'
        )
        search_view = self.env.ref(
            'complete_purchase_accountant.view_purchase_order_line_search_accrual'
        )
        pivot_view = self.env.ref(
            'complete_purchase_accountant.view_purchase_order_line_pivot_accrual'
        )
        views = Model.get_views([
            (list_view.id, 'list'), (search_view.id, 'search'), (pivot_view.id, 'pivot')
        ])['views']
        list_arch = views['list']['arch']
        self.assertIn('js_class="account_reports.AccrualListView"', list_arch)
        self.assertIn('create="0"', list_arch)
        for fname in (
            'order_id', 'partner_id', 'product_id', 'product_qty',
            'qty_received_at_date', 'qty_invoiced_at_date', 'amount_to_invoice_at_date',
        ):
            self.assertIn(f'name="{fname}"', list_arch)
        search_arch = views['search']['arch']
        self.assertIn('name="bill_to_receive"', search_arch)
        self.assertIn('name="prepaid_expense"', search_arch)
        self.assertIn("('bill_to_receive', 'in', [True])", search_arch)
        self.assertIn("('prepaid_expense', 'in', [True])", search_arch)
        pivot_arch = views['pivot']['arch']
        for fname in (
            'qty_received_at_date', 'qty_invoiced_at_date', 'amount_to_invoice_at_date',
        ):
            self.assertIn(f'name="{fname}"', pivot_arch)

    def test_02_actions_domains_and_menus(self):
        bill_action = self.env.ref(
            'complete_purchase_accountant.action_purchase_order_line_accrual_bill_to_receive'
        )
        prepaid_action = self.env.ref(
            'complete_purchase_accountant.action_purchase_order_line_accrual_billed_not_received'
        )
        for action in (bill_action, prepaid_action):
            self.assertEqual(action.res_model, 'purchase.order.line')
            self.assertEqual(action.view_mode, 'list,pivot')
            self.assertEqual(
                [list(item) for item in action.views],
                [
                    [self.env.ref(
                        'complete_purchase_accountant.view_purchase_order_line_list_accrual'
                    ).id, 'list'],
                    [self.env.ref(
                        'complete_purchase_accountant.view_purchase_order_line_pivot_accrual'
                    ).id, 'pivot'],
                ],
            )
        self.assertEqual(
            ast.literal_eval(bill_action.domain),
            [('bill_to_receive', 'in', [True]), ('state', '=', 'purchase')],
        )
        self.assertEqual(
            ast.literal_eval(prepaid_action.domain),
            [('prepaid_expense', 'in', [True]), ('state', '=', 'purchase')],
        )
        parent = self.env.ref('complete_purchase_accountant.menu_purchase_accrual')
        self.assertEqual(parent.name, 'Purchases')
        self.assertEqual(parent.parent_id, self.env.ref('account.account_audit_menu'))
        bill_menu = self.env.ref('complete_purchase_accountant.menu_purchase_bills_to_receive')
        prepaid_menu = self.env.ref(
            'complete_purchase_accountant.menu_purchase_billed_not_received'
        )
        self.assertEqual(bill_menu.parent_id, parent)
        self.assertEqual(prepaid_menu.parent_id, parent)
        self.assertEqual(bill_menu.action, bill_action)
        self.assertEqual(prepaid_menu.action, prepaid_action)
        visible = self.env['ir.ui.menu'].with_user(self.accountant)._visible_menu_ids()
        for menu in (parent, bill_menu, prepaid_menu):
            self.assertIn(menu.id, visible)

    def test_03_list_domains_return_the_right_lines(self):
        bill_order = self._create_order()
        bill_line = bill_order.order_line
        bill_line.qty_received = 6.0
        prepaid_order = self._create_order()
        prepaid_line = prepaid_order.order_line
        self._bill_and_post(prepaid_order, 4.0)
        # Billed ahead of receipt: the bill is posted for 4, the receipt resets to 0.
        prepaid_line.qty_received = 0.0
        plain_order = self._create_order()
        plain_line = plain_order.order_line

        Line = self.env['purchase.order.line']
        bill_action = self.env.ref(
            'complete_purchase_accountant.action_purchase_order_line_accrual_bill_to_receive'
        )
        prepaid_action = self.env.ref(
            'complete_purchase_accountant.action_purchase_order_line_accrual_billed_not_received'
        )
        bill_domain = ast.literal_eval(bill_action.domain)
        prepaid_domain = ast.literal_eval(prepaid_action.domain)
        # The custom search fields only accept 'in' in CE; the action domains use it.
        self.assertEqual(Line.search(bill_domain), bill_line)
        self.assertEqual(Line.search(prepaid_domain), prepaid_line)
        self.assertNotIn(plain_line, Line.search(bill_domain))
        self.assertNotIn(plain_line, Line.search(prepaid_domain))
        # The same lines through the menu filters (search_default_*).
        self.assertIn(bill_line, Line.search([('bill_to_receive', 'in', [True])]))
        self.assertIn(prepaid_line, Line.search([('prepaid_expense', 'in', [True])]))
        self.assertNotIn(bill_line, Line.search([('prepaid_expense', 'in', [True])]))

    def test_04_action_runs_for_accountant_user(self):
        order = self._create_order()
        order.order_line.qty_received = 6.0
        result = self.env['ir.actions.act_window'].with_user(self.accountant)._for_xml_id(
            'complete_purchase_accountant.action_purchase_order_line_accrual_bill_to_receive'
        )
        self.assertEqual(result['res_model'], 'purchase.order.line')
        self.assertEqual(
            result.get('xml_id'),
            'complete_purchase_accountant.action_purchase_order_line_accrual_bill_to_receive',
        )
        domain = ast.literal_eval(result['domain'])
        lines = self.env['purchase.order.line'].with_user(self.accountant).search(domain)
        self.assertIn(order.order_line, lines)

    def test_05_settings_block_fields_and_persistence(self):
        Account = self.env['account.account']
        btr = Account.with_company(self.company).create({
            'code': '219010',
            'name': 'Bills to Receive - settings test',
            'account_type': 'liability_current',
        })
        bnr = Account.with_company(self.company).create({
            'code': '159010',
            'name': 'Billed Not Received - settings test',
            'account_type': 'asset_current',
        })
        # CE already owns the company fields; the settings expose them without redefining.
        for fname in ('account_bills_to_receive_id', 'account_billed_not_received_id'):
            self.assertIn(fname, self.env['res.company']._fields)
            field = self.env['res.config.settings']._fields[fname]
            self.assertEqual(field.type, 'many2one')
            self.assertEqual(field.comodel_name, 'account.account')
            self.assertTrue(field.related.endswith(fname))
            self.assertFalse(field.readonly)
            self.assertTrue(field.help)

        settings = self.env['res.config.settings'].with_company(self.company).create({
            'account_bills_to_receive_id': btr.id,
            'account_billed_not_received_id': bnr.id,
        })
        settings.execute()
        self.env.flush_all()
        self.assertEqual(self.company.account_bills_to_receive_id, btr)
        self.assertEqual(self.company.account_billed_not_received_id, bnr)

        admin = self.env.ref('base.user_admin')
        admin.group_ids |= self.env.ref('account.group_account_manager')
        admin_env = self.env(user=admin, su=True, context=dict(self.env.context))
        arch = (
            admin_env['res.config.settings'].get_views([(False, 'form')])['views']['form']['arch']
        )
        root = etree.fromstring(arch.encode())
        setting = root.xpath("//setting[@id='complete_purchase_accrual_accounts']")
        self.assertEqual(len(setting), 1)
        for fname in ('account_bills_to_receive_id', 'account_billed_not_received_id'):
            self.assertEqual(len(setting[0].xpath(f".//field[@name='{fname}']")), 1)
        # Anchored inside CE Default Accounts, after the Product Accounts setting.
        self.assertEqual(len(setting[0].xpath("ancestor::block[@id='default_accounts']")), 1)
        product_accounts = root.xpath("//setting[@id='product_accounts']")
        self.assertEqual(len(product_accounts), 1)
        following = product_accounts[0].xpath("following-sibling::setting[1]")
        self.assertEqual(following[0].get('id'), 'complete_purchase_accrual_accounts')

    def test_06_at_date_pivot_aggregates_match_computed_fields(self):
        today = fields.Date.context_today(self.env['purchase.order.line'])
        accrual_date = today - timedelta(days=2)
        bill_line = self._create_order(qty=10.0, price_unit=100.0).order_line
        bill_line.qty_received = 6.0
        billed_line = self._create_order(qty=4.0, price_unit=100.0).order_line
        billed_line.qty_received = 4.0
        bill_action = billed_line.order_id.action_create_invoice()
        bill = self.env['account.move'].browse(bill_action['res_id'])
        bill.invoice_date = accrual_date
        bill.action_post()
        billed_line.qty_received = 0.0
        Line = self.env['purchase.order.line'].with_context(
            accrual_entry_date=fields.Date.to_string(accrual_date)
        )
        lines = Line.browse((bill_line | billed_line).ids)
        expected_received = sum(lines.mapped('qty_received_at_date'))
        expected_invoiced = sum(lines.mapped('qty_invoiced_at_date'))
        expected_amount = sum(lines.mapped('amount_to_invoice_at_date'))
        self.assertAlmostEqual(expected_received, 6.0)
        self.assertAlmostEqual(expected_invoiced, 4.0)
        # Received is the manual quantity (no receipt history at date): 6*100 - 4*100.
        self.assertAlmostEqual(expected_amount, 6.0 * 100.0 - 4.0 * 100.0)

        domain = [('id', 'in', lines.ids)]
        groups = Line._read_group(
            domain,
            groupby=['partner_id'],
            aggregates=[
                'qty_received_at_date:sum',
                'qty_invoiced_at_date:sum',
                'amount_to_invoice_at_date:sum',
                'qty_received_at_date:max',
                'amount_to_invoice_at_date:min',
            ],
        )
        self.assertEqual(len(groups), 1)
        partner, received, invoiced, amount, max_received, min_amount = groups[0]
        self.assertEqual(partner, self.partner_a)
        self.assertAlmostEqual(received, expected_received)
        self.assertAlmostEqual(invoiced, expected_invoiced)
        self.assertAlmostEqual(amount, expected_amount)
        self.assertAlmostEqual(max_received, 6.0)
        self.assertAlmostEqual(min_amount, -400.0)

        # The pivot RPC call goes through formatted_read_grouping_sets.
        formatted = Line.formatted_read_grouping_sets(
            domain,
            [['partner_id'], ['product_id']],
            [
                'qty_received_at_date:sum',
                'qty_invoiced_at_date:sum',
                'amount_to_invoice_at_date:sum',
                '__count',
            ],
        )
        self.assertAlmostEqual(
            formatted[0][0]['qty_received_at_date:sum'], expected_received
        )
        self.assertAlmostEqual(
            formatted[0][0]['amount_to_invoice_at_date:sum'], expected_amount
        )
        self.assertEqual(formatted[0][0]['__count'], 2)
        # The group's generated domain narrows to the same lines when re-read.
        self.assertEqual(Line.search(formatted[0][0]['__extra_domain']), lines)

    def test_07_at_date_aggregate_follows_accrual_date_context(self):
        today = fields.Date.context_today(self.env['purchase.order.line'])
        line = self._create_order(qty=10.0, price_unit=100.0).order_line
        line.qty_received = 4.0
        bill = self._bill_and_post(line.order_id, 4.0)
        bill.invoice_date = today
        Line = self.env['purchase.order.line']
        today_sum = Line.with_context(
            accrual_entry_date=fields.Date.to_string(today),
        )._read_group([('id', '=', line.id)], ['partner_id'], ['qty_invoiced_at_date:sum'])
        self.assertAlmostEqual(today_sum[0][1], 4.0)
        past_sum = Line.with_context(
            accrual_entry_date=fields.Date.to_string(today - timedelta(days=2)),
        )._read_group([('id', '=', line.id)], ['partner_id'], ['qty_invoiced_at_date:sum'])
        self.assertAlmostEqual(past_sum[0][1], 0.0)
        # Standard stored aggregates keep their SQL behaviour.
        stored = Line.with_context(accrual_entry_date=fields.Date.to_string(today))._read_group(
            [('id', '=', line.id)], ['partner_id'], ['product_qty:sum']
        )
        self.assertAlmostEqual(stored[0][1], 10.0)

    def test_08_tr_po_lists_the_new_labels(self):
        module_dir = Path(__file__).resolve().parents[1]
        entries = _po_entries(module_dir / 'i18n' / 'tr.po')
        for msgid in (
            'Bills To Receive',
            'Billed Not Received',
            'Purchases',
            'Purchase Accrual Accounts:',
            'Bills to Receive',
            'Billed Not Received',
        ):
            self.assertIn(msgid, entries, f'missing tr.po msgid: {msgid}')
            self.assertTrue(entries[msgid].strip(), f'empty translation for: {msgid}')


@tagged('post_install', '-at_install')
class TestPurchaseAccrualListsBrowser(HttpCase):
    def test_chrome_bill_to_receive_list_and_pivot(self):
        partner = self.env['res.partner'].create({'name': 'UI Vendor Accrual'})
        product = self.env['product.product'].create({
            'name': 'Purchase Accrual UI Product',
            'type': 'service',
            'purchase_method': 'receive',
            'list_price': 100.0,
            'standard_price': 60.0,
            'supplier_taxes_id': [Command.clear()],
        })
        order = self.env['purchase.order'].create({
            'partner_id': partner.id,
            'order_line': [Command.create({
                'name': product.name,
                'product_id': product.id,
                'product_qty': 10.0,
                'uom_id': product.uom_id.id,
                'price_unit': 100.0,
                'tax_ids': [Command.clear()],
            })],
        })
        order.button_confirm()
        order.order_line.qty_received = 6.0
        self.env.flush_all()
        code = '''
        (async () => {
            const waitFor = async (fn, what, ms = 25000) => {
                const end = Date.now() + ms;
                while (Date.now() < end) {
                    try { if (fn()) return; } catch (e) {}
                    await new Promise((r) => setTimeout(r, 100));
                }
                throw new Error('timeout waiting for ' + what);
            };
            await waitFor(() => document.querySelector('.o_list_view'), 'list view');
            await waitFor(
                () => document.querySelector('.o_list_view').textContent
                    .includes('UI Vendor Accrual'),
                'vendor row'
            );
            const text = document.querySelector('.o_list_view').textContent;
            if (!text.includes('Purchase Accrual UI Product')) {
                throw new Error('product row missing');
            }
            for (const col of ['Received', 'Billed', 'Amount']) {
                if (!text.includes(col)) throw new Error('column missing: ' + col);
            }
            const pivotBtn = document.querySelector(
                'nav.o_cp_switch_buttons button.o_switch_view.o_pivot'
            );
            if (!pivotBtn) throw new Error('pivot switch missing');
            pivotBtn.click();
            await waitFor(() => document.querySelector('.o_pivot_view'), 'pivot view');
            await waitFor(() => document.querySelector('.o_pivot_cell_value'), 'pivot cell');
            if (document.querySelector('.o_error_dialog')) {
                throw new Error('error dialog shown');
            }
            console.log('test successful');
        })().catch((e) => {
            console.error('ACCRUAL_UI_FAIL:', e && e.message ? e.message : e);
            throw e;
        });
        '''
        self.browser_js(
            '/odoo/action-complete_purchase_accountant.'
            'action_purchase_order_line_accrual_bill_to_receive',
            code,
            login='admin',
            ready="document.readyState === 'complete'",
            timeout=120,
        )
