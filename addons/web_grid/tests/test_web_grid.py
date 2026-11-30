# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWebGrid(TransactionCase):
    def test_01_view_type_validation_and_unlink_cleanup(self):
        view = self.env["ir.ui.view"].create(
            {
                "name": "test.web_grid.valid",
                "model": "res.currency.rate",
                "type": "grid",
                "arch": (
                    '<grid string="Rates" editable="1" create_inline="1" display_empty="1">'
                    '<field name="currency_id" type="row"/>'
                    '<field name="name" type="col">'
                    '<range name="day" string="Day" span="day" step="day" hotkey="e"/>'
                    '<range name="week" string="Week" span="week" step="day" '
                    'hotkey="w" default="1"/>'
                    '<range name="month" string="Month" span="month" step="day" hotkey="m"/>'
                    "</field>"
                    '<field name="rate" type="measure"/>'
                    "</grid>"
                ),
            }
        )
        self.assertEqual(view.type, "grid")
        self.assertEqual(view._get_view_info()["grid"]["icon"], "grid_view")

        action = self.env["ir.actions.act_window"].create(
            {
                "name": "Rates Grid",
                "res_model": "res.currency.rate",
                "view_mode": "grid,list",
            }
        )
        act_view = self.env["ir.actions.act_window.view"].create(
            {
                "act_window_id": action.id,
                "view_mode": "grid",
                "view_id": view.id,
            }
        )
        view.unlink()
        self.assertFalse(act_view.exists())
        self.assertNotIn("grid", action.view_mode.split(","))

        # Reject invalid root attribute
        with self.assertRaises(ValidationError):
            self.env["ir.ui.view"].create(
                {
                    "name": "test.web_grid.bad_attr",
                    "model": "res.currency.rate",
                    "type": "grid",
                    "arch": (
                        '<grid bogus_attr="1">'
                        '<field name="name" type="col"/>'
                        '<field name="rate" type="measure"/>'
                        "</grid>"
                    ),
                }
            )

    def test_02_base_hooks_and_matrix_read(self):
        currency = self.env["res.currency"].create({"name": "WG1", "symbol": "W1"})
        Rate = self.env["res.currency.rate"]
        d1 = date(2026, 11, 9)
        d2 = date(2026, 11, 11)
        Rate.create(
            [
                {"currency_id": currency.id, "name": d1, "rate": 3.0},
                {"currency_id": currency.id, "name": d2, "rate": 4.5},
            ]
        )

        self.assertEqual(Rate.grid_unavailability("2026-11-08", "2026-11-14"), {})
        with self.assertRaises(NotImplementedError):
            Rate.grid_update_cell([], "rate", 1.0)

        matrix = Rate.web_grid_read_matrix(
            domain=[("currency_id", "=", currency.id)],
            row_fields=["currency_id"],
            section_field=False,
            col_field="name",
            measure_field="rate",
            start_date="2026-11-08",
            end_date="2026-11-14",
            step="day",
        )
        self.assertEqual(len(matrix["entries"]), 2)
        total = sum(e["value"] for e in matrix["entries"])
        self.assertAlmostEqual(total, 7.5)
