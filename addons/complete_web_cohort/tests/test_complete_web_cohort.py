# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteWebCohort(TransactionCase):
    def test_cohort_view_validation(self):
        view = self.env["ir.ui.view"].create({
            "name": "test.cohort.valid",
            "model": "res.partner",
            "type": "cohort",
            "arch": (
                '<cohort string="Partner Cohort" date_start="create_date" '
                'date_stop="write_date" interval="month" mode="retention"/>'
            ),
        })
        self.assertEqual(view.type, "cohort")
        self.assertEqual(view._get_view_info()["cohort"]["icon"], "view_column")

        with self.assertRaises(ValidationError):
            self.env["ir.ui.view"].create({
                "name": "test.cohort.bad_interval",
                "model": "res.partner",
                "type": "cohort",
                "arch": (
                    '<cohort string="Bad" date_start="create_date" '
                    'date_stop="write_date" interval="decade"/>'
                ),
            })

    def test_cohort_retention_and_churn_math(self):
        Partner = self.env["res.partner"]
        p1 = Partner.create({"name": "Cohort A1", "color": 10})
        p2 = Partner.create({"name": "Cohort A2", "color": 30})
        # Flush ORM computations before setting deterministic timestamps in SQL
        self.env.flush_all()
        # Set deterministic Jan 2026 cohort: p1 stops in Jan (+0), p2 stops in Mar (+2)
        self.env.cr.execute(
            "UPDATE res_partner SET create_date = %s, write_date = %s WHERE id = %s",
            ("2026-01-10 10:00:00", "2026-01-20 10:00:00", p1.id),
        )
        self.env.cr.execute(
            "UPDATE res_partner SET create_date = %s, write_date = %s WHERE id = %s",
            ("2026-01-15 10:00:00", "2026-03-18 10:00:00", p2.id),
        )
        Partner.invalidate_model(["create_date", "write_date"])

        ret = Partner.complete_cohort_read(
            domain=[("id", "in", [p1.id, p2.id])],
            date_start="create_date",
            date_stop="write_date",
            measure="__count",
            interval="month",
            mode="retention",
            timeline="forward",
            periods=4,
        )
        self.assertEqual(len(ret["rows"]), 1)
        row = ret["rows"][0]
        self.assertEqual(row["key"], "2026-01-01")
        self.assertEqual(row["total_value"], 2.0)
        # +0: both active (100%), +1: only p2 (50%), +2: only p2 (50%), +3: none (0%)
        self.assertEqual([c["percentage"] for c in row["cells"]], [100.0, 50.0, 50.0, 0.0])

        # Churn mode is exact complement
        churn = Partner.complete_cohort_read(
            domain=[("id", "in", [p1.id, p2.id])],
            date_start="create_date",
            date_stop="write_date",
            measure="__count",
            interval="month",
            mode="churn",
            timeline="forward",
            periods=4,
        )
        self.assertEqual(
            [c["percentage"] for c in churn["rows"][0]["cells"]], [0.0, 50.0, 50.0, 100.0]
        )

        # Weighted numeric measure (color: p1=10, p2=30 -> total=40; at +1 p2=30/40 = 75%)
        weighted = Partner.complete_cohort_read(
            domain=[("id", "in", [p1.id, p2.id])],
            date_start="create_date",
            date_stop="write_date",
            measure="color",
            interval="month",
            mode="retention",
            timeline="forward",
            periods=4,
        )
        self.assertEqual(weighted["rows"][0]["total_value"], 40.0)
        self.assertEqual(weighted["rows"][0]["cells"][1]["percentage"], 75.0)
        self.assertEqual(weighted["avg_columns"][1], 75.0)


@tagged("post_install", "-at_install")
class TestCompleteWebCohortUI(HttpCase):
    def test_cohort_view_renders_in_browser(self):
        p = self.env["res.partner"].create({"name": "Cohort UI Probe"})
        self.env.flush_all()
        today_str = date.today().strftime("%Y-%m-%d 08:00:00")
        self.env.cr.execute(
            "UPDATE res_partner SET create_date = %s, write_date = %s WHERE id = %s",
            (today_str, today_str, p.id),
        )
        self.env["res.partner"].invalidate_model(["create_date", "write_date"])
        view = self.env["ir.ui.view"].create({
            "name": "test.partner.cohort.ui",
            "model": "res.partner",
            "type": "cohort",
            "arch": (
                '<cohort string="Partner Cohort UI" date_start="create_date" '
                'date_stop="write_date" interval="month" mode="retention"/>'
            ),
        })
        action = self.env["ir.actions.act_window"].create({
            "name": "Cohort UI Probe",
            "res_model": "res.partner",
            "view_mode": "cohort,list",
            "view_id": view.id,
            "domain": [("id", "=", p.id)],
            "path": "complete-cohort-probe",
        })
        self.browser_js(
            f"/odoo/action-{action.id}",
            """
            (async () => {
                const deadline = Date.now() + 20000;
                while (Date.now() < deadline) {
                    const pct = document.querySelector(".o_cohort_pct");
                    if (pct && pct.textContent.trim() === "100%") {
                        console.log("test successful");
                        return;
                    }
                    await new Promise((r) => setTimeout(r, 100));
                }
                console.error("Cohort cell 100% never appeared");
            })();
            """,
            ready="!!document.querySelector('.o_complete_cohort_view')",
            login="admin",
        )
