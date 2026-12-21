# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import io
import zipfile

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestAccountBaseImport(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create(
            {
                "name": "Base Import Company",
                "country_id": cls.env.ref("base.be").id,
                "currency_id": cls.env.ref("base.EUR").id,
            }
        )
        admin = cls.env.ref("base.user_admin").sudo()
        admin.company_ids = [Command.link(cls.company.id)]
        cls.env["account.chart.template"].try_loading(
            "generic_coa", company=cls.company, install_demo=False
        )
        cls.env = cls.env(context={**cls.env.context, "allowed_company_ids": [cls.company.id]})
        cls.env.user.sudo().write({"company_ids": [Command.link(cls.company.id)]})

    def test_01_account_upsert_by_code_and_mapping_validation(self):
        Account = self.env["account.account"].with_company(self.company)
        account = Account.create(
            {
                "name": "Base Import Bank",
                "code": "999900",
                "account_type": "asset_cash",
                "company_ids": [Command.set([self.company.id])],
            }
        )
        result = Account.with_context(import_file=True).load(
            ["code", "name"], [["999900", "Renamed Base Import Bank"]]
        )
        self.assertFalse([m for m in result["messages"] if m["type"] == "error"])
        account.invalidate_recordset(["name"])
        self.assertEqual(account.name, "Renamed Base Import Bank")
        self.assertEqual(
            Account.search_count(
                [("code", "=", "999900"), ("company_ids", "in", [self.company.id])]
            ),
            1,
        )
        with self.assertRaises(UserError):
            Account.with_context(import_file=True).load(
                ["code", "code_mapping_ids/company_id"], [["999900", str(self.company.id)]]
            )

    def test_02_move_line_import_splitting_and_journals(self):
        Account = self.env["account.account"].with_company(self.company)
        debit_account = Account.create(
            {
                "name": "Import Debit Account",
                "code": "998001",
                "account_type": "expense",
                "company_ids": [Command.set([self.company.id])],
            }
        )
        credit_account = Account.create(
            {
                "name": "Import Credit Account",
                "code": "998002",
                "account_type": "income",
                "company_ids": [Command.set([self.company.id])],
            }
        )
        fields = [
            "journal_id",
            "move_id",
            "date",
            "account_id",
            "name",
            "debit",
            "credit",
        ]
        data = [
            [
                "Import Journal",
                "M1",
                "2026-04-01",
                "Import Debit Account",
                "Debit line",
                "100.0",
                "0.0",
            ],
            [
                "Import Journal",
                "M1",
                "2026-04-01",
                "Import Credit Account",
                "Credit line",
                "0.0",
                "100.0",
            ],
            [
                "Import Journal",
                "M2",
                "2026-04-02",
                "Import Debit Account",
                "Debit two",
                "50.0",
                "0.0",
            ],
            [
                "Import Journal",
                "M2",
                "2026-04-02",
                "Import Credit Account",
                "Credit two",
                "0.0",
                "50.0",
            ],
        ]
        result = self.env["account.move.line"].with_context(import_file=True).load(fields, data)
        self.assertFalse([m for m in result["messages"] if m["type"] == "error"])
        journal = (
            self.env["account.journal"]
            .with_company(self.company)
            .search(
                [("company_id", "=", self.company.id), ("name", "=", "Import Journal")], limit=1
            )
        )
        self.assertTrue(journal.exists())
        self.assertFalse(journal.sequence_override_regex)
        moves = (
            self.env["account.move"]
            .with_company(self.company)
            .search([("company_id", "=", self.company.id), ("ref", "in", ["M1", "M2"])])
        )
        self.assertEqual(len(moves), 2)
        self.assertTrue(all(move.state == "draft" for move in moves))
        self.assertTrue(all(move.journal_id == journal for move in moves))
        for move in moves:
            self.assertEqual(len(move.line_ids), 2)
            self.assertAlmostEqual(sum(move.line_ids.mapped("balance")), 0.0, places=2)
        m1 = moves.filtered(lambda m: m.ref == "M1")
        self.assertEqual(str(m1.date), "2026-04-01")
        self.assertEqual(set(m1.line_ids.mapped("account_id")), {debit_account, credit_account})
        with self.assertRaises(UserError):
            self.env["account.move.line"].with_context(import_file=True).load(
                ["account_id", "debit", "credit"], [["Import Debit Account", "1.0", "0.0"]]
            )

    def test_03_import_summary_and_actions(self):
        Account = self.env["account.account"].with_company(self.company)
        account = Account.search([("company_ids", "in", [self.company.id])], limit=1)
        partner = self.env["res.partner"].create({"name": "Summary Partner"})
        tax = (
            self.env["account.tax"]
            .with_company(self.company)
            .search([("company_id", "=", self.company.id)], limit=1)
        )
        journal = (
            self.env["account.journal"]
            .with_company(self.company)
            .search([("company_id", "=", self.company.id)], limit=1)
        )
        move = (
            self.env["account.move"]
            .with_company(self.company)
            .create(
                {
                    "move_type": "entry",
                    "journal_id": journal.id,
                    "line_ids": [
                        Command.create(
                            {"name": "A", "account_id": account.id, "debit": 10.0, "credit": 0.0}
                        ),
                        Command.create(
                            {"name": "B", "account_id": account.id, "debit": 0.0, "credit": 10.0}
                        ),
                    ],
                }
            )
        )
        summary = self.env["account.import.summary"].create(
            {
                "import_summary_account_ids": [Command.set(account.ids)],
                "import_summary_journal_ids": [Command.set(journal.ids)],
                "import_summary_move_ids": [Command.set(move.ids)],
                "import_summary_partner_ids": [Command.set(partner.ids)],
                "import_summary_tax_ids": [Command.set(tax.ids)] if tax else False,
            }
        )
        self.assertEqual(summary.import_summary_len_accounts, "1 accounts imported")
        self.assertEqual(summary.import_summary_len_journals, "1 journals imported")
        self.assertEqual(summary.import_summary_len_moves, "1 moves imported")
        self.assertEqual(summary.import_summary_len_partners, "1 partners imported")
        self.assertTrue(summary.import_summary_have_data)
        action = summary.action_open_summary_view()
        self.assertEqual(action["res_model"], "account.import.summary")
        self.assertEqual(action["res_id"], summary.id)
        self.assertEqual(summary.action_open_account_view()["domain"][0][2], account.ids)
        self.assertEqual(summary.action_open_move_view()["domain"][0][2], move.ids)
        self.assertEqual(summary.action_open_partner_view()["res_model"], "res.partner")
        self.assertEqual(summary.action_open_journal_view()["res_model"], "account.journal")
        if tax:
            self.assertEqual(summary.action_open_tax_view()["res_model"], "account.tax")

    def test_04_client_actions_assets_and_views(self):
        guide = self.env.ref("account_base_import.action_open_import_guide")
        self.assertEqual(guide.tag, "account_import_guide")
        coa = self.env.ref("account_base_import.action_open_coa_setup")
        self.assertEqual(coa.res_model, "account.account")
        for xmlid, model in (
            ("account_base_import.action_account_import", "account.account"),
            ("account_base_import.action_account_move_line_import", "account.move.line"),
            ("account_base_import.action_partner_import", "res.partner"),
            ("account_base_import.action_asset_import", "account.asset"),
            ("account_base_import.action_depreciation_model_import", "account.asset.profile"),
        ):
            action = self.env.ref(xmlid)
            self.assertEqual(action.tag, "account_import_action")
            self.assertEqual(action.params["model"], model)
            self.assertIn(model, self.env)
        self.assertTrue(self.env.ref("account_base_import.view_account_base_import_list"))
        settings_view = self.env.ref("account_base_import.res_config_settings_import_view_form")
        self.assertIn("accounting_import", settings_view.arch_db or "")

    def test_05_asset_template_download(self):
        self.authenticate("admin", "admin")
        resp = self.url_open(f"/web/binary/download_asset_template/{self.company.id}")
        self.assertEqual(resp.status_code, 200)
        content = resp.content
        self.assertTrue(content.startswith(b"PK"))
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = archive.namelist()
            self.assertIn("xl/workbook.xml", names)
            workbook_xml = archive.read("xl/workbook.xml").decode("utf-8")
            self.assertIn("Assets", workbook_xml)
            self.assertIn("Depreciation Models", workbook_xml)
