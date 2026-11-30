# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests.common import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSpreadsheetEditionAccount(TransactionCase):
    def test_fiscal_year_metadata_standard_and_custom_calendar(self):
        if "spreadsheet.dashboard" not in self.env:
            return
        section = self.env["spreadsheet.dashboard.group"].create({"name": "Accounting Test"})
        board = self.env["spreadsheet.dashboard"].create(
            {
                "name": "FY Standard Board",
                "dashboard_group_id": section.id,
            }
        )
        meta = board._get_spreadsheet_metadata()
        self.assertIn("current_fiscal_year_start", meta)
        self.assertIn("current_fiscal_year_end", meta)
        self.assertRegex(meta["current_fiscal_year_start"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertRegex(meta["current_fiscal_year_end"], r"^\d{4}-\d{2}-\d{2}$")

        # Non-calendar fiscal year (e.g. ending March 31) shifts start to April 1
        company = self.env.company
        company.write({"fiscalyear_last_month": "3", "fiscalyear_last_day": 31})
        shifted = board._get_spreadsheet_metadata()
        self.assertTrue(shifted["current_fiscal_year_start"].endswith("-04-01"))
        self.assertTrue(shifted["current_fiscal_year_end"].endswith("-03-31"))


@tagged("post_install", "-at_install")
class TestSpreadsheetEditionAccountHttp(HttpCase):
    def test_http_data_endpoint_carries_fiscal_year_bounds(self):
        if "spreadsheet.dashboard" not in self.env:
            return
        section = self.env["spreadsheet.dashboard.group"].create({"name": "Accounting HTTP"})
        board = self.env["spreadsheet.dashboard"].create(
            {
                "name": "FY HTTP Board",
                "dashboard_group_id": section.id,
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        self.authenticate("admin", "admin")
        resp = self.url_open(f"/spreadsheet/data/spreadsheet.dashboard/{board.id}")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body.get("current_fiscal_year_start"))
        self.assertTrue(body.get("current_fiscal_year_end"))
