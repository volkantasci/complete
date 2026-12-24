# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Browser (Chrome) tests for Bank Matching and invoice-form delta UI."""
from odoo import Command, fields
from odoo.tests import Form, HttpCase, tagged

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
class TestBankMatchingDeltaUI(HttpCase):
    browser_size = "1600x900"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.partner = cls.env["res.partner"].create({"name": "UI Delta Partner"})
        cls.bank_journal = cls.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", cls.company.id)], limit=1
        )
        cls.sale_journal = cls.env["account.journal"].search(
            [("type", "=", "sale"), ("company_id", "=", cls.company.id)], limit=1
        )
        cls.income = cls.env["account.account"].search(
            [("account_type", "=", "income"), ("company_ids", "in", [cls.company.id])],
            limit=1,
        )
        cls.invoice = cls.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "journal_id": cls.sale_journal.id,
                "partner_id": cls.partner.id,
                "invoice_date": fields.Date.context_today(cls.env.user),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "UI line",
                            "account_id": cls.income.id,
                            "quantity": 1.0,
                            "price_unit": 100.0,
                        }
                    )
                ],
            }
        )
        cls.statement_line = cls.env["account.bank.statement.line"].create(
            {
                "journal_id": cls.bank_journal.id,
                "payment_ref": "UI delta statement line",
                "amount": 100.0,
                "partner_id": cls.partner.id,
            }
        )
        cls.statement_line.set_account_bank_statement_line(
            cls.income.id, label="UI delta counterpart"
        )
        cls.statement_line.invalidate_recordset()
        cls.suspense_line = cls.env["account.bank.statement.line"].create(
            {
                "journal_id": cls.bank_journal.id,
                "payment_ref": "UI delta suspense line",
                "amount": 55.0,
                "partner_id": cls.partner.id,
            }
        )
        cls.widget_line = cls.env["account.bank.statement.line"].create(
            {
                "journal_id": cls.bank_journal.id,
                "payment_ref": "UI delta widget line",
                "amount": 100.0,
                "partner_id": cls.partner.id,
            }
        )

    def test_d12_edit_line_footer_focus_and_suspense(self):
        self.browser_js(
            "/odoo/action-account_accountant."
            "action_bank_statement_line_transactions_kanban",
            f"""
            (async () => {{
                {WAIT_HELPER}
                const findCard = (ref) => [...document.querySelectorAll(
                    '.o_bank_rec_card'
                )].find((c) => (c.textContent || '').includes(ref));
                const counterpartCard = await waitFor(
                    () => findCard('UI delta statement line'),
                    'counterpart card'
                );
                const counterpartName = counterpartCard.querySelector(
                    '.o_bank_rec_line_name'
                );
                if (!counterpartName) {{
                    throw new Error('Counterpart line name missing');
                }}
                clickEl(counterpartName);
                await waitFor(
                    () => document.querySelector('.o_bank_rec_edit_line_form'),
                    'edit line dialog'
                );
                await waitFor(
                    () => document.querySelector(
                        '.o_bank_rec_edit_line_form [name="account_id"] input'
                    ),
                    'account field'
                );
                const focused = document.activeElement;
                if (!focused || !focused.closest('[name="account_id"]')) {{
                    throw new Error(
                        'Expected account focus; got ' + (focused && focused.outerHTML)
                    );
                }}
                const visibleButtons = [...document.querySelectorAll(
                    '.modal button, .modal .o_form_button_save, .modal .o_form_button_cancel'
                )].filter((b) => b.offsetParent !== null);
                const footerButtons = visibleButtons
                    .filter((b) => ['Save', 'Discard', 'Delete'].includes(
                        (b.textContent || '').trim()))
                    .map((b) => (b.textContent || '').trim());
                if (JSON.stringify(footerButtons) !==
                    JSON.stringify(['Save', 'Discard', 'Delete'])) {{
                    throw new Error(
                        'Unexpected footer order: ' + JSON.stringify(footerButtons)
                    );
                }}
                const hotkeys = visibleButtons
                    .filter((b) => ['Save', 'Discard', 'Delete'].includes(
                        (b.textContent || '').trim()))
                    .map((b) => b.getAttribute('data-hotkey'));
                if (JSON.stringify(hotkeys) !== JSON.stringify(['q', 'x', 'd'])) {{
                    throw new Error('Unexpected footer hotkeys: ' + JSON.stringify(hotkeys));
                }}
                console.log('test successful');
            }})().catch((e) => {{ console.error(e); throw e; }});
            """,
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )
        # Focus context and suspense line flags through the server-side API.
        susp = self.suspense_line._seek_for_lines()[1]
        self.assertTrue(susp, "Expected a suspense line on the default statement line")
        self.assertTrue(susp.is_suspense_line)
        act = self.suspense_line.edit_reconcile_line(
            susp.id, focus_field="account"
        )
        self.assertEqual(act["context"]["bank_rec_focus_field"], "account")
        others = self.statement_line._seek_for_lines()[2]
        self.assertTrue(others)
        self.assertFalse(any(others.mapped("is_suspense_line")))
        # Editing/saving a suspense line without changing its account must not change it.
        original_account = susp.account_id
        original_name = susp.name
        susp.with_context(bank_rec_edit_line=True).write({"name": "changed"})
        self.assertEqual(susp.account_id, original_account)
        self.assertEqual(susp.name, original_name)
        # Suspense footer shows only Discard in the browser.
        self.browser_js(
            "/odoo/action-account_accountant."
            "action_bank_statement_line_transactions_kanban",
            f"""
            (async () => {{
                {WAIT_HELPER}
                const findCard = (ref) => [...document.querySelectorAll(
                    '.o_bank_rec_card'
                )].find((c) => (c.textContent || '').includes(ref));
                const suspenseCard = await waitFor(
                    () => findCard('UI delta suspense line'),
                    'suspense card'
                );
                const suspenseName = suspenseCard.querySelector(
                    '.o_bank_rec_line_name'
                );
                clickEl(suspenseName);
                await waitFor(
                    () => document.querySelector('.o_bank_rec_edit_line_form'),
                    'suspense edit dialog'
                );
                await waitFor(
                    () => document.querySelector(
                        '.modal .o_form_view, .modal .modal-body'
                    ),
                    'suspense dialog content'
                );
                await waitFor(
                    () => [...document.querySelectorAll('.modal button')]
                        .some((b) => b.offsetParent !== null &&
                            (b.textContent || '').trim() === 'Discard'),
                    'suspense discard button'
                );
                const buttons = [...document.querySelectorAll('.modal button')]
                    .filter((b) => b.offsetParent !== null)
                    .map((b) => (b.textContent || '').trim());
                if (buttons.includes('Save') || buttons.includes('Delete')) {{
                    throw new Error(
                        'Suspense footer must hide Save/Delete: ' + buttons.join(',')
                    );
                }}
                if (!buttons.includes('Discard')) {{
                    throw new Error('Suspense footer missing Discard');
                }}
                console.log('test successful');
            }})().catch((e) => {{ console.error(e); throw e; }});
            """,
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )

    def test_d14_outstanding_widget_and_d15_product_column(self):
        self.env["product.product"].create(
            {"name": "UI Delta Product", "type": "service"}
        )
        self.browser_js(
            f"/odoo/action-account.action_move_out_invoice_type/"
            f"{self.invoice.id}?cids={self.company.id}",
            f"""
            (async () => {{
                {WAIT_HELPER}
                await waitFor(
                    () => document.querySelector('.o_form_view'),
                    'invoice form'
                );
                await waitFor(
                    () => document.querySelector(
                        '.o_field_widget[name="invoice_outstanding_credits_debits_widget"]'
                    ),
                    'outstanding widget field'
                );
                await waitFor(
                    () => document.querySelector(
                        '.o_field_x2many_list_row_add button'
                    ),
                    'add line control'
                );
                if (document.querySelector('.o_data_row [name="product_id"]')) {{
                    throw new Error('Product column must be hidden initially');
                }}
                const rowsBefore = document.querySelectorAll('.o_data_row').length;
                clickEl(document.querySelector(
                    '.o_field_x2many_list_row_add button'
                ));
                await waitFor(
                    () => document.querySelectorAll('.o_data_row').length >
                        rowsBefore,
                    'new invoice line row'
                );
                // A line added without a product keeps the product column hidden.
                if (document.querySelector('.o_data_row [name="product_id"]')) {{
                    throw new Error(
                        'Product column must stay hidden for a line without a product'
                    );
                }}
                await waitFor(
                    () => document.querySelector(
                        '.o_data_row .o_account_label_text textarea'
                    ),
                    'editable label textarea'
                );
                const labelTextarea = document.querySelector(
                    '.o_data_row .o_account_label_text textarea'
                );
                labelTextarea.focus();
                labelTextarea.value = 'UI Delta Product';
                labelTextarea.dispatchEvent(
                    new Event('input', {{ bubbles: true }})
                );
                await waitFor(
                    () => [...document.querySelectorAll(
                        '.o_m2o_overlay .o-autocomplete--dropdown-item'
                    )].find((el) => (el.textContent || '')
                        .includes('UI Delta Product')),
                    'product autocomplete item'
                );
                const option = [...document.querySelectorAll(
                    '.o_m2o_overlay .o-autocomplete--dropdown-item'
                )].find((el) => (el.textContent || '')
                    .includes('UI Delta Product'));
                option.click();
                await waitFor(
                    () => document.querySelector(
                        '.o_data_row [name="product_id"]:not(.o_field_empty)'
                    ),
                    'product selected on line'
                );
                await waitFor(
                    () => document.querySelector(
                        '.o_data_row [name="product_id"]'
                    ).offsetParent !== null,
                    'product column visible'
                );
                // Discard the unsaved test line so no dirty form remains.
                const discard = document.querySelector(
                    '.o_form_button_cancel'
                );
                if (discard) {{
                    discard.click();
                    await waitFor(
                        () => !document.querySelector('.o_form_dirty'),
                        'form clean after discard'
                    );
                }}
                console.log('test successful');
            }})().catch((e) => {{ console.error(e); throw e; }});
            """,
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )
        # D14: saved draft shows the widget; unsaved form shows none.
        self.assertFalse(self.widget_line.is_reconciled)
        invoice = self.invoice
        invoice.invoice_outstanding_credits_debits_widget = False
        invoice.invalidate_recordset(["invoice_outstanding_credits_debits_widget"])
        widget = invoice.invoice_outstanding_credits_debits_widget
        self.assertTrue(widget)
        self.assertEqual(widget["move_id"], invoice._origin.id)
        self.assertTrue(
            any(
                item.get("statement_line")
                and item.get("move_id") == self.widget_line.move_id.id
                for item in widget["content"]
            )
        )
        with Form(
            self.env["account.move"].with_context(default_move_type="out_invoice")
        ) as invoice_form:
            self.assertFalse(
                invoice_form.invoice_outstanding_credits_debits_widget
            )
        # D15: invoice line widget is assigned on the invoice form view.
        view = self.env["ir.ui.view"].search(
            [("name", "=", "complete.account.move.form.invoice.deltas")]
        )
        self.assertIn("account_invoice_line_product_label_o2m", str(view.arch_base))
