# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import FollowupCommon


@tagged("post_install", "-at_install")
class TestFollowupTotals(FollowupCommon):

    def test_01_partner_totals_and_status(self):
        invoice = self._invoice(self.partner, amount=150, due_days_ago=10)
        self.assertGreater(invoice.amount_residual, 0)
        self.partner.invalidate_recordset()
        self.assertAlmostEqual(self.partner.followup_total_due, 150.0, places=2)
        self.assertAlmostEqual(self.partner.followup_total_overdue, 150.0, places=2)
        self.assertEqual(self.partner.followup_overdue_invoice_count, 1)
        self.assertEqual(self.partner.followup_status, "overdue")

    def test_02_no_followup_excluded(self):
        self._invoice(self.partner_no_follow, amount=80, due_days_ago=5)
        self._invoice(self.partner, amount=150, due_days_ago=10)
        self.partner_no_follow.invalidate_recordset()
        self.assertEqual(self.partner_no_follow.followup_status, "none")
        self.assertEqual(self.partner_no_follow.followup_total_due, 0.0)
        self.assertEqual(self.partner_no_follow.followup_total_overdue, 0.0)
        self.partner.invalidate_recordset()
        self.assertAlmostEqual(self.partner.followup_total_due, 150.0, places=2)

    def test_03_invoice_send_reminder_action(self):
        invoice = self._invoice(self.partner, amount=120, due_days_ago=10)
        action = invoice.action_followup_send_reminder()
        self.assertEqual(action["res_model"], "complete.followup.reminder.wizard")
        self.assertEqual(action["target"], "new")
        self.assertEqual(action["context"]["default_invoice_ids"], [(6, 0, invoice.ids)])
        self.assertEqual(action["context"]["default_partner_ids"], [(6, 0, self.partner.ids)])

    def test_04_send_reminder_wizard_batch(self):
        invoice = self._invoice(self.partner, amount=120, due_days_ago=10)
        wiz = self.env["complete.followup.reminder.wizard"].create(
            {
                "partner_ids": [(6, 0, self.partner.ids)],
                "invoice_ids": [(6, 0, invoice.ids)],
            }
        )
        self.assertEqual(wiz.invoice_count, 1)
        self.assertAlmostEqual(wiz.overdue_amount, 120.0, places=2)
        mails_before = self.env["mail.mail"].search_count([])
        action = wiz.action_send()
        self.assertEqual(action["type"], "ir.actions.act_window_close")
        mails = self.env["mail.mail"].search([])
        self.assertGreater(len(mails), mails_before)
        self.assertTrue(any(m.email_to == self.partner.email for m in mails))
        invoice.invalidate_recordset()
        self.assertEqual(invoice.followup_reminder_count, 1)
        self.assertEqual(
            invoice.followup_last_reminder_date,
            fields.Date.context_today(self.env.user),
        )
        self.partner.invalidate_recordset()
        self.assertEqual(
            self.partner.followup_last_reminder_date,
            fields.Date.context_today(self.env.user),
        )

    def test_05_second_run_does_not_duplicate(self):
        invoice = self._invoice(self.partner, amount=120, due_days_ago=10)
        wiz = self.env["complete.followup.reminder.wizard"].create(
            {
                "partner_ids": [(6, 0, self.partner.ids)],
                "invoice_ids": [(6, 0, invoice.ids)],
            }
        )
        wiz.action_send()
        sent_lines = invoice.credit_control_line_ids.filtered(
            lambda line: line.state == "sent"
        )
        self.assertEqual(len(sent_lines), 1)
        wiz2 = self.env["complete.followup.reminder.wizard"].create(
            {
                "partner_ids": [(6, 0, self.partner.ids)],
                "invoice_ids": [(6, 0, invoice.ids)],
            }
        )
        wiz2.action_send()
        self.assertEqual(
            len(
                invoice.credit_control_line_ids.filtered(
                    lambda line: line.state == "sent"
                )
            ),
            1,
        )

    def test_06_no_overdue_raises(self):
        invoice = self._invoice(self.partner, amount=50, due_days_ago=-5)
        wiz = self.env["complete.followup.reminder.wizard"].create(
            {
                "partner_ids": [(6, 0, self.partner.ids)],
                "invoice_ids": [(6, 0, invoice.ids)],
            }
        )
        with self.assertRaises(UserError):
            wiz.action_send()

    def test_07_not_posted_invoice_action_raises(self):
        invoice = self._invoice(self.partner, amount=50, due_days_ago=5, post=False)
        with self.assertRaises(UserError):
            invoice.action_followup_send_reminder()
