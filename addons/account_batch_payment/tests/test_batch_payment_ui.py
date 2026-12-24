# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Browser (Chrome) tests for batch suggestion UI and wizard view."""
from odoo import fields
from odoo.tests import HttpCase, tagged

WAIT_HELPER = """
async function waitFor(predicate, label, timeoutMs = 20000) {
    const start = Date.now();
    while (Date.now() - start < timeoutMs) {
        let hit = null;
        try { hit = predicate(); } catch (e) { hit = null; }
        if (hit) { return hit; }
        await new Promise((r) => setTimeout(r, 150));
    }
    throw new Error('Timed out waiting for: ' + label);
}
async function clickEl(el) {
    el.dispatchEvent(new MouseEvent('click', {
        bubbles: true,
        cancelable: true,
    }));
}
"""


@tagged("post_install", "-at_install")
class TestBatchPaymentDeltaUI(HttpCase):
    browser_size = "1600x900"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.partner = cls.env["res.partner"].create({"name": "Batch UI Partner"})
        cls.bank_journal = cls.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", cls.company.id)], limit=1
        )
        cls.manual_line = cls.bank_journal.inbound_payment_method_line_ids.filtered(
            lambda line: line.code == "manual"
        )[:1]
        cls.pay = cls.env["account.payment"].create(
            {
                "payment_type": "inbound",
                "partner_type": "customer",
                "partner_id": cls.partner.id,
                "amount": 100.0,
                "journal_id": cls.bank_journal.id,
                "payment_method_line_id": cls.manual_line.id,
                "company_id": cls.company.id,
            }
        )
        cls.pay.action_post()
        cls.batch = cls.env["account.batch.payment"].browse(
            cls.pay.create_batch_payment()["res_id"]
        )
        cls.batch.validate_batch()
        cls.statement_line = cls.env["account.bank.statement.line"].create(
            {
                "journal_id": cls.bank_journal.id,
                "date": fields.Date.context_today(cls.env.user),
                "payment_ref": "Batch suggestion UI line",
                "amount": 100.0,
                "partner_id": cls.partner.id,
            }
        )
        cls.cancelled_pay = cls.env["account.payment"].create(
            {
                "payment_type": "inbound",
                "partner_type": "customer",
                "partner_id": cls.partner.id,
                "amount": 80.0,
                "journal_id": cls.bank_journal.id,
                "payment_method_line_id": cls.manual_line.id,
                "company_id": cls.company.id,
            }
        )
        cls.cancelled_pay.action_post()
        cls.cancelled_pay.action_cancel()
        cls.ok_pay = cls.env["account.payment"].create(
            {
                "payment_type": "inbound",
                "partner_type": "customer",
                "partner_id": cls.partner.id,
                "amount": 60.0,
                "journal_id": cls.bank_journal.id,
                "payment_method_line_id": cls.manual_line.id,
                "company_id": cls.company.id,
            }
        )
        cls.ok_pay.action_post()

    def test_d44_batches_button_suggestion_and_dialog_order(self):
        if not hasattr(
            self.env["account.bank.statement.line"], "get_bank_rec_card_data"
        ):
            self.skipTest("account_accountant Bank Matching not installed")
        data = self.env["account.bank.statement.line"].get_bank_rec_card_data(
            [self.statement_line.id]
        )
        card = data[self.statement_line.id]
        self.assertGreaterEqual(card["batch_count"], 1)
        self.assertEqual(card["suggested_batch_count"], 1)
        self.assertIn(self.batch.id, card["suggested_batch_ids"])
        self.browser_js(
            "/odoo/action-account_accountant."
            "action_bank_statement_line_transactions_kanban",
            f"""
            (async () => {{
                {WAIT_HELPER}
                const batchButton = await waitFor(
                    () => document.querySelector('.o_bank_rec_batches_btn'),
                    'batches button'
                );
                const badge = batchButton.querySelector('.badge');
                if (!badge || (badge.textContent || '').trim() !== '1') {{
                    throw new Error('Expected suggestion count 1 on batches button');
                }}
                clickEl(batchButton);
                await waitFor(
                    () => document.querySelector('.o_list_view'),
                    'batch selection list'
                );
                await waitFor(
                    () => document.querySelector('.o_data_row'),
                    'batch selection rows'
                );
                console.log('test successful');
            }})().catch((e) => {{ console.error(e); throw e; }});
            """,
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )
        # Preferred ids sorting check in SQL order.
        p2 = self.env["account.payment"].create(
            {
                "payment_type": "inbound",
                "partner_type": "customer",
                "partner_id": self.partner.id,
                "amount": 40.0,
                "journal_id": self.bank_journal.id,
                "payment_method_line_id": self.manual_line.id,
                "company_id": self.company.id,
            }
        )
        p2.action_post()
        batch2 = self.env["account.batch.payment"].browse(
            p2.create_batch_payment()["res_id"]
        )
        ordered = self.env["account.batch.payment"].with_context(
            preferred_batch_ids=[self.batch.id]
        ).search([("id", "in", (self.batch | batch2).ids)])
        self.assertEqual(ordered[0], self.batch)
        # List view hides Amount and shows Residual Amount.
        arch = self.env.ref("account_batch_payment.view_batch_payment_list").arch
        self.assertIn('optional="hide"', arch)
        self.assertIn("amount_residual_currency", arch)

    def test_d43_create_batch_button_in_wizard_and_ui(self):
        action = (self.ok_pay | self.cancelled_pay).with_context(
            open_create_batch_error_wizard=True
        ).create_batch_payment()
        wizard = self.env["account.create.batch.error.wizard"].browse(action["res_id"])
        view_arch = self.env.ref(
            "account_batch_payment.view_create_batch_error_wizard_form"
        ).arch
        self.assertIn("action_create_batch", view_arch)
        self.assertIn("Create Batch", view_arch)
        result = wizard.action_create_batch()
        self.assertEqual(result["res_model"], "account.batch.payment")
        batch = self.env["account.batch.payment"].browse(result["res_id"])
        self.assertIn(self.ok_pay, batch.payment_ids)
        self.assertNotIn(self.cancelled_pay, batch.payment_ids)
        self.browser_js(
            f"/odoo/action-account_batch_payment.action_batch_payment_in"
            f"?cids={self.company.id}",
            f"""
            (async () => {{
                {WAIT_HELPER}
                await waitFor(
                    () => document.querySelector(
                        '.o_bp_list .o_data_row, .o_list_view .o_data_row'
                    ),
                    'batch list row'
                );
                console.log('test successful');
            }})().catch((e) => {{ console.error(e); throw e; }});
            """,
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )
        ui_ok_pay = self.env["account.payment"].create(
            {
                "payment_type": "inbound",
                "partner_type": "customer",
                "partner_id": self.partner.id,
                "amount": 70.0,
                "journal_id": self.bank_journal.id,
                "payment_method_line_id": self.manual_line.id,
                "company_id": self.company.id,
            }
        )
        ui_ok_pay.action_post()
        ui_bad_pay = self.env["account.payment"].create(
            {
                "payment_type": "inbound",
                "partner_type": "customer",
                "partner_id": self.partner.id,
                "amount": 75.0,
                "journal_id": self.bank_journal.id,
                "payment_method_line_id": self.manual_line.id,
                "company_id": self.company.id,
            }
        )
        ui_bad_pay.action_post()
        ui_bad_pay.action_cancel()
        wizard_id = self.env["account.create.batch.error.wizard"].create(
            {
                "error_message": "Select valid payments only.",
                "payment_ids": [(6, 0, (ui_ok_pay | ui_bad_pay).ids)],
            }
        ).id
        self.browser_js(
            f"/odoo/action-account_batch_payment.action_batch_payment_in"
            f"?cids={self.company.id}",
            f"""
            (async () => {{
                {WAIT_HELPER}
                await waitFor(
                    () => odoo.__WOWL_DEBUG__ &&
                        odoo.__WOWL_DEBUG__.root,
                    'odoo debug root'
                );
                await waitFor(
                    () => document.querySelector(
                        '.o_bp_list .o_data_row, .o_list_view .o_data_row'
                    ),
                    'batch list row'
                );
                const env = odoo.__WOWL_DEBUG__.root.env;
                await env.services.action.doAction({{
                    type: "ir.actions.act_window",
                    res_model: "account.create.batch.error.wizard",
                    res_id: {wizard_id},
                    view_mode: "form",
                    views: [[false, "form"]],
                    target: "new",
                }});
                const createBtn = await waitFor(
                    () => document.querySelector('.o_bp_create_batch_btn'),
                    'create batch wizard button'
                );
                clickEl(createBtn);
                await waitFor(
                    () => document.querySelector('.o_bp_sheet'),
                    'new batch form'
                );
                await waitFor(
                    () => document.querySelector('.o_bp_form'),
                    'batch form'
                );
                console.log('test successful');
            }})().catch((e) => {{ console.error(e); throw e; }});
            """,
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )
        ui_ok_pay.invalidate_recordset(["batch_payment_id"])
        ui_bad_pay.invalidate_recordset(["batch_payment_id"])
        self.assertTrue(ui_ok_pay.batch_payment_id)
        self.assertIn(ui_ok_pay, ui_ok_pay.batch_payment_id.payment_ids)
        self.assertFalse(ui_bad_pay.batch_payment_id)
