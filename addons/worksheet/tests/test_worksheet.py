# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from markupsafe import Markup
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged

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
