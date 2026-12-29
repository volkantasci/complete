# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import fields
from odoo.tests import tagged

from .common import FollowupCommon


@tagged("post_install", "-at_install")
class TestFollowupCron(FollowupCommon):

    def _run(self):
        policy = self.company.credit_policy_id
        self.assertEqual(policy, self.policy)
        return self.env["ir.cron"]._cron_followup_run_credit_control()

    def test_01_cron_creates_lines_once_per_level(self):
        today = fields.Date.context_today(self.env.user)
        self.env["res.partner"].create(
            {
                "name": "Cron Customer",
                "email": "cron@example.com",
                "property_account_receivable_id": self.receivable.id,
            }
        )
        partner = self.env["res.partner"].search([("name", "=", "Cron Customer")], limit=1)
        # 15 days overdue: OCA level 1 (10 days net) applies
        invoice = self._invoice(partner, amount=300, due_days_ago=15)
        # The existing OCA runs restrict dates: the engine forbids a run older than
        # the last line, so today's run should generate the 10-day level line.
        runs = self._run()
        self.assertTrue(runs)
        lines = invoice.credit_control_line_ids
        self.assertEqual(len(lines), 1)
        first_line = lines[:1]
        self.assertEqual(first_line.policy_level_id.level, 1)
        # second call the same day does not create another run or line
        runs_again = self._run()
        self.assertEqual(runs_again, runs)
        self.assertEqual(len(invoice.credit_control_line_ids), 1)
        self.assertEqual(first_line.date, today)

    def test_02_disabled_company_skipped(self):
        self.company.followup_auto_reminder = False
        self.assertFalse(self._run())
        self.company.followup_auto_reminder = True
