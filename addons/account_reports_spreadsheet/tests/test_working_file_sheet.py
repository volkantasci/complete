# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo import Command
from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger
from psycopg2 import IntegrityError


@tagged("post_install", "-at_install")
class TestWorkingFileSpreadsheet(HttpCase):
    def test_a23_working_file_sheet_lifecycle_and_uniqueness(self) -> None:
        audit_type = self.env.ref("account_reports.audit_working_file_type")
        wf_one = self.env["account.return"].create(
            {
                "name": "FY 2026 Audit A",
                "type_id": audit_type.id,
                "date_from": date(2026, 1, 1),
                "date_to": date(2026, 12, 31),
            }
        )
        wf_two = self.env["account.return"].create(
            {
                "name": "FY 2026 Audit B",
                "type_id": audit_type.id,
                "date_from": date(2026, 1, 1),
                "date_to": date(2026, 12, 31),
            }
        )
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
        # Embedded action is registered on the audit checks view
        emb = self.env.ref("account_reports_spreadsheet.account_audit_spreadsheet_embedded_action")
        self.assertEqual(emb.name, "Spreadsheet")
        # Selector metadata & session flag
        sel = sheet._get_spreadsheet_selector()
        self.assertEqual(sel["model"], "account.working.file.sheet")
        self.env.ref("base.user_admin").sudo().group_ids = [
            Command.link(self.env.ref("account.group_account_readonly").id)
        ]
        self.authenticate("admin", "admin")
        resp = self.url_open("/web")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b'"can_insert_in_spreadsheet": true', resp.content)
