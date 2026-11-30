# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteWebGrid(TransactionCase):
    def test_grid_view_validation_accepts_valid_arch_and_rejects_missing_measure(self):
        view = self.env["ir.ui.view"].create(
            {
                "name": "test.grid.valid",
                "model": "res.partner",
                "type": "grid",
                "arch": (
                    '<grid string="Partners" editable="1">'
                    '<field name="country_id" type="row"/>'
                    '<field name="create_date" type="col"/>'
                    '<field name="color" type="measure"/>'
                    "</grid>"
                ),
            }
        )
        self.assertEqual(view.type, "grid")
        self.assertEqual(view._get_view_info()["grid"]["icon"], "grid_view")

        with self.assertRaises(ValidationError):
            self.env["ir.ui.view"].create(
                {
                    "name": "test.grid.invalid",
                    "model": "res.partner",
                    "type": "grid",
                    "arch": ('<grid string="Broken"><field name="create_date" type="col"/></grid>'),
                }
            )

    def test_grid_read_and_inline_adjust(self):
        # Use res.currency.rate (date + float rate + currency_id) which exists in base.
        currency = self.env["res.currency"].create(
            {
                "name": "XGD",
                "symbol": "XG",
            }
        )
        Rate = self.env["res.currency.rate"]
        mon = date(2026, 6, 1)  # Monday
        wed = date(2026, 6, 3)  # Wednesday
        Rate.create(
            [
                {"currency_id": currency.id, "name": mon, "rate": 2.5},
                {"currency_id": currency.id, "name": wed, "rate": 4.0},
            ]
        )

        data = Rate.complete_grid_read(
            domain=[("currency_id", "=", currency.id)],
            row_fields=["currency_id"],
            col_field="name",
            measure_field="rate",
            span="week",
            anchor="2026-06-03",
        )
        self.assertEqual(len(data["columns"]), 7)
        self.assertEqual(data["range_start"], "2026-06-01")
        self.assertEqual(len(data["rows"]), 1)
        row = data["rows"][0]
        self.assertAlmostEqual(row["values"][0], 2.5)
        self.assertAlmostEqual(row["values"][2], 4.0)
        self.assertAlmostEqual(row["total"], 6.5)
        self.assertAlmostEqual(data["grand_total"], 6.5)

        # Inline edit updates existing Wednesday cell (+1.5 -> 5.5)
        adj = Rate.complete_grid_adjust(
            domain=[("currency_id", "=", currency.id)],
            row_domain=row["domain"],
            col_field="name",
            col_start="2026-06-03",
            col_end="2026-06-04",
            measure_field="rate",
            new_value=5.5,
            old_value=4.0,
        )
        self.assertAlmostEqual(adj["delta"], 1.5)
        self.assertAlmostEqual(Rate.browse(adj["record_id"]).rate, 5.5)

        # Inline edit on empty Friday cell creates a new record (rate = 3.0)
        created = Rate.complete_grid_adjust(
            domain=[("currency_id", "=", currency.id)],
            row_domain=row["domain"],
            col_field="name",
            col_start="2026-06-05",
            col_end="2026-06-06",
            measure_field="rate",
            new_value=3.0,
            old_value=0.0,
        )
        self.assertTrue(created["record_id"])
        self.assertAlmostEqual(Rate.browse(created["record_id"]).rate, 3.0)

        # Year span aggregates into 12 monthly columns
        year_data = Rate.complete_grid_read(
            domain=[("currency_id", "=", currency.id)],
            row_fields=["currency_id"],
            col_field="name",
            measure_field="rate",
            span="year",
            anchor="2026-06-03",
        )
        self.assertEqual(len(year_data["columns"]), 12)
        self.assertAlmostEqual(year_data["rows"][0]["values"][5], 11.0)


@tagged("post_install", "-at_install")
class TestCompleteWebGridUI(HttpCase):
    def test_grid_view_renders_in_browser(self):
        currency = self.env["res.currency"].create({"name": "XGU", "symbol": "XU"})
        today = date.today()
        self.env["res.currency.rate"].create(
            {
                "currency_id": currency.id,
                "name": today,
                "rate": 7.25,
            }
        )
        view = self.env["ir.ui.view"].create(
            {
                "name": "test.currency.rate.grid.ui",
                "model": "res.currency.rate",
                "type": "grid",
                "arch": (
                    '<grid string="Currency Grid" editable="1">'
                    '<field name="currency_id" type="row"/>'
                    '<field name="name" type="col"/>'
                    '<field name="rate" type="measure"/>'
                    "</grid>"
                ),
            }
        )
        action = self.env["ir.actions.act_window"].create(
            {
                "name": "Grid UI Probe",
                "res_model": "res.currency.rate",
                "view_mode": "grid,list",
                "view_id": view.id,
                "domain": [("currency_id", "=", currency.id)],
                "path": "complete-grid-probe",
            }
        )
        self.assertTrue(action.id)
        self.browser_js(
            f"/odoo/action-{action.id}",
            """
            (async () => {
                const deadline = Date.now() + 20000;
                while (Date.now() < deadline) {
                    const total = document.querySelector(".o_grid_grand_total");
                    if (total && total.textContent.trim() === "7.25") {
                        console.log("test successful");
                        return;
                    }
                    await new Promise((r) => setTimeout(r, 100));
                }
                console.error("Grid grand total 7.25 never appeared");
            })();
            """,
            ready="!!document.querySelector('.o_grid_view')",
            login="admin",
        )
