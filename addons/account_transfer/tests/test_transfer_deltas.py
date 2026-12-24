# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestTransferDeltas(TransactionCase):
    def test_d46_start_date_frequency_grid(self):
        company = self.env.company
        journal = self.env["account.journal"].search(
            [("type", "=", "general"), ("company_id", "=", company.id)], limit=1
        )
        model = self.env["account.transfer.model"].create(
            {
                "name": "Grid Transfer",
                "journal_id": journal.id,
                "date_start": date(2019, 6, 1),
                "frequency": "month",
            }
        )
        company.fiscalyear_lock_date = date(2019, 10, 31)
        company.hard_lock_date = False
        self.assertEqual(model._determine_start_date(), date(2019, 10, 1))
        model.frequency = "quarter"
        self.assertEqual(model._determine_start_date(), date(2019, 9, 1))
        model.frequency = "year"
        self.assertEqual(model._determine_start_date(), date(2019, 6, 1))
        company.fiscalyear_lock_date = date(2019, 6, 1)
        self.assertEqual(model._determine_start_date(), date(2019, 6, 1))
        company.hard_lock_date = date(2019, 10, 31)
        model.frequency = "month"
        self.assertEqual(model._determine_start_date(), date(2019, 10, 1))
