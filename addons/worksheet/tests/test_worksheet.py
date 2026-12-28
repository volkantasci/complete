# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from markupsafe import Markup
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import SQL

TINY_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4"
    "nGP4z8DwHwAFAAH/iZk9HQAAAABJRU5ErkJggg=="
)


@tagged("post_install", "-at_install")
class TestWorksheetCore(TransactionCase):
    def test_a15_format_props_sections_and_types(self):
        tpl = self.env["worksheet.template"].create(
            {
                "name": "Lab Inspection Form",
                "res_model": "res.partner",
            }
        )
        raw_props = [
            {
                "name": "s_open",
                "type": "separator",
                "string": "Visible Section",
                "fold_by_default": False,
            },
            {"name": "d1", "type": "date", "string": "Check Date", "value": "2026-11-10"},
            {
                "name": "sel1",
                "type": "selection",
                "string": "Grade",
                "selection": [["ok", "Pass <A&B>"]],
                "value": "ok",
            },
            {"name": "chk1", "type": "boolean", "string": "Seal OK", "value": True},
            {"name": "dec1", "type": "float", "string": "Mass", "value": 4.5678, "suffix": "kg"},
            {
                "name": "tg1",
                "type": "tags",
                "string": "Flags",
                "tags": [["clean", "Clean", 10], ["urgent", "Urgent", 1]],
                "value": ["clean", "urgent"],
            },
            {"name": "txt1", "type": "text", "string": "Notes", "value": "Line one\nLine two"},
            {"name": "sig1", "type": "signature", "string": "Signature", "value": TINY_PNG_B64},
            {
                "name": "s_fold",
                "type": "separator",
                "string": "Internal Folded",
                "fold_by_default": True,
            },
            {"name": "secret", "type": "char", "string": "Hidden Note", "value": "Must be omitted"},
        ]
        formatted = tpl.format_props(raw_props)
        names = [item["name"] for item in formatted]
        self.assertIn("Visible Section", names)
        self.assertNotIn("Hidden Note", names)
        self.assertNotIn("Internal Folded", names)

        by_name = {item["name"]: item for item in formatted}
        self.assertIsInstance(by_name["Grade"]["value"], Markup)
        self.assertEqual(str(by_name["Grade"]["value"]), "Pass &lt;A&amp;B&gt;")
        self.assertIs(by_name["Seal OK"]["value"], True)
        self.assertTrue(by_name["Seal OK"]["readonly"])
        self.assertIn("4.57", by_name["Mass"]["value"])
        self.assertTrue(by_name["Mass"]["value"].endswith("kg"))
        self.assertEqual(len(by_name["Flags"]["value"]), 2)
        self.assertIn("background-color:", by_name["Flags"]["value"][0]["style"])
        self.assertEqual(by_name["Signature"]["value"], TINY_PNG_B64)

        # Currency defaults to active company currency
        self.assertEqual(tpl.currency_id, self.env.company.currency_id)

    def test_a16_invalid_host_model_rejected(self):
        with self.assertRaises(ValidationError):
            self.env["worksheet.template"].create(
                {
                    "name": "Broken Template",
                    "res_model": "nonexistent.worksheet.host",
                }
            )

    def test_a28_currency_sql_matches_record_computation(self):
        # R28: the currency field declares its SQL computation method and SQL consumers
        # (search, ordering, grouping) return the same value as the record computation.
        Template = self.env["worksheet.template"]
        other_currency = self.env["res.currency"].with_context(active_test=False).search(
            [("id", "!=", self.env.company.currency_id.id)], limit=1
        )
        if not other_currency:
            other_currency = self.env["res.currency"].create({"name": "WSC", "symbol": "W$"})
        other = self.env["res.company"].create(
            {"name": "Worksheet Other Co", "currency_id": other_currency.id}
        )
        template_company = Template.create({"name": "With Company", "company_id": other.id})
        template_env = Template.create({"name": "Environment Company"})
        expected_other = template_company.company_id.currency_id or self.env.company.currency_id
        expected_env = self.env.company.currency_id
        # record-based computation
        self.assertEqual(template_company.currency_id, expected_other)
        self.assertEqual(template_env.currency_id, expected_env)
        # SQL-based search / ordering / grouping
        both_companies = Template.with_context(
            allowed_company_ids=[self.env.company.id, other.id]
        )
        # SQL consumers (search, ordering, read group) use the SQL currency expression.
        self.env.flush_all()
        search_sql = str(
            both_companies._search([("currency_id", "=", expected_other.id)]).select()
        )
        self.assertIn("res_company", search_sql)
        self.assertIn(
            template_company, both_companies.search([("currency_id", "=", expected_other.id)])
        )
        self.assertIn(
            template_env, both_companies.search([("currency_id", "=", expected_env.id)])
        )
        ordered = both_companies.search([], order="currency_id asc, id asc")
        self.assertTrue(ordered)
        groups = both_companies.read_group([], ["currency_id"], ["id:count"])
        grouped_ids = {group[0] for group in groups}
        self.assertIn(expected_other.id, grouped_ids)
        self.assertIn(expected_env.id, grouped_ids)
        # the SQL method itself returns the coalesced company / environment fallback
        sql_expr = template_company._compute_sql_currency_id(
            self.env["worksheet.template"]._as_query().table
        )
        self.assertIsInstance(sql_expr, SQL)

    def test_a28_missing_fold_by_default_is_unfolded(self):
        # R28: a separator with no explicit value and no fold_by_default key must not raise
        # a key error; it renders its section unfolded.
        tpl = self.env["worksheet.template"].create({"name": "Fold Fallback"})
        props = [
            {"name": "sep_loose", "type": "separator", "string": "Loose Section"},
            {"name": "note_loose", "type": "char", "string": "Note", "value": "Kept"},
        ]
        formatted = tpl.format_props(props)
        names = [item["name"] for item in formatted]
        self.assertIn("Loose Section", names)
        self.assertIn("Note", names)
        self.assertIn("Kept", [item["value"] for item in formatted])
        # explicit value and fold_by_default flag keep their fold behaviour
        hidden = tpl.format_props(
            [
                {
                    "name": "sep_fold",
                    "type": "separator",
                    "string": "Folded by flag",
                    "fold_by_default": True,
                },
                {"name": "hidden_note", "type": "char", "string": "Hidden", "value": "No"},
                {
                    "name": "sep_open",
                    "type": "separator",
                    "string": "Opened explicitly",
                    "value": False,
                },
                {"name": "visible_note", "type": "char", "string": "Visible", "value": "Yes"},
            ]
        )
        hidden_names = [item["name"] for item in hidden]
        self.assertNotIn("Folded by flag", hidden_names)
        self.assertNotIn("Hidden", hidden_names)
        self.assertIn("Opened explicitly", hidden_names)
        self.assertIn("Visible", hidden_names)
