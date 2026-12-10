# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo import Command
from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger
from psycopg2 import IntegrityError


@tagged("post_install", "-at_install")
class TestWorkingFileSpreadsheet(HttpCase):
    def _create_audit_file(self, title: str):
        audit_kind = self.env.ref("account_reports.audit_working_file_type")
        period_start = date(2026, 1, 1)
        period_end = date(2026, 12, 31)
        return self.env["account.return"].create(
            {
                "name": title,
                "type_id": audit_kind.id,
                "date_from": period_start,
                "date_to": period_end,
            }
        )

    def _create_scoped_user(self, login: str, group_xmlids: list[str]):
        gids = [self.env.ref(xid).id for xid in group_xmlids]
        return (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": login,
                    "login": login,
                    "password": login,
                    "group_ids": [Command.set(gids)],
                }
            )
        )

    def test_a23_working_file_sheet_lifecycle_and_uniqueness(self) -> None:
        wf_one = self._create_audit_file("FY 2026 Audit A")
        wf_two = self._create_audit_file("FY 2026 Audit B")
        action = wf_one.action_open_working_file_sheet()
        self.assertEqual(action["tag"], "action_open_working_file_sheet")
        sheet = wf_one.working_file_sheet_id
        self.assertTrue(sheet)
        self.assertEqual(action["params"]["spreadsheet_id"], sheet.id)
        # Re-opening returns the identical sheet (1-to-1)
        again = wf_one.action_open_working_file_sheet()
        self.assertEqual(again["params"]["spreadsheet_id"], sheet.id)
        # Linking the same spreadsheet to a second working file fails UNIQUE constraint
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError):
            with self.env.cr.savepoint():
                wf_two.write({"working_file_sheet_id": sheet.id})
                self.env.flush_all()
        # Embedded action targets the active audit working file record
        emb = self.env.ref("account_reports_spreadsheet.account_audit_spreadsheet_embedded_action")
        self.assertEqual(emb.name, "Spreadsheet")
        self.assertEqual(emb.parent_res_model, "account.return")
        # Selector metadata reflects workbook model
        sel = sheet._get_spreadsheet_selector()
        self.assertEqual(sel["model"], "account.working.file.sheet")

    def test_a25_spreadsheet_insert_flag_requires_accountant_group(self) -> None:
        self._create_scoped_user(
            "wf_readonly_user",
            ["base.group_user", "account.group_account_readonly"],
        )
        self._create_scoped_user(
            "wf_accountant_user",
            ["base.group_user", "account.group_account_user"],
        )
        self.authenticate("wf_readonly_user", "wf_readonly_user")
        ro_resp = self.url_open("/web")
        self.assertEqual(ro_resp.status_code, 200)
        self.assertIn(b'"can_insert_in_spreadsheet": false', ro_resp.content)
        self.authenticate("wf_accountant_user", "wf_accountant_user")
        acc_resp = self.url_open("/web")
        self.assertEqual(acc_resp.status_code, 200)
        self.assertIn(b'"can_insert_in_spreadsheet": true', acc_resp.content)
