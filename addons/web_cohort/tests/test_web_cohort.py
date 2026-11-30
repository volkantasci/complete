# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import io
import json
from datetime import date
from urllib.parse import unquote

from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWebCohortBackend(TransactionCase):
    def test_01_view_type_validation_and_postprocess(self):
        view = self.env["ir.ui.view"].create(
            {
                "name": "test.web_cohort.valid",
                "model": "res.partner",
                "type": "cohort",
                "arch": (
                    '<cohort string="Partners Cohort" date_start="create_date" '
                    'date_stop="write_date" interval="month" mode="retention" timeline="forward"/>'
                ),
            }
        )
        self.assertEqual(view.type, "cohort")
        self.assertEqual(view._get_view_info()["cohort"]["icon"], "oi_view-cohort")

        # Missing required date_stop rejected
        with self.assertRaises(ValidationError):
            self.env["ir.ui.view"].create(
                {
                    "name": "test.web_cohort.missing_stop",
                    "model": "res.partner",
                    "type": "cohort",
                    "arch": '<cohort string="Bad" date_start="create_date"/>',
                }
            )

        # Invalid interval rejected
        with self.assertRaises(ValidationError):
            self.env["ir.ui.view"].create(
                {
                    "name": "test.web_cohort.bad_interval",
                    "model": "res.partner",
                    "type": "cohort",
                    "arch": (
                        '<cohort string="Bad" date_start="create_date" '
                        'date_stop="write_date" interval="century"/>'
                    ),
                }
            )

    def test_02_get_cohort_data_retention_churn_backward_A5(self):
        Partner = self.env["res.partner"]
        p1 = Partner.create({"name": "Cohort R1", "color": 10})
        p2 = Partner.create({"name": "Cohort R2", "color": 30})
        p3 = Partner.create({"name": "Cohort R3", "color": 20})
        self.env.flush_all()

        # May 2026 cohort: p1 stops May (+0), p2 stops Jul (+2), p3 stops Sep (+4)
        self.env.cr.execute(
            "UPDATE res_partner SET create_date = %s, write_date = %s WHERE id = %s",
            ("2026-05-05 10:00:00", "2026-05-15 10:00:00", p1.id),
        )
        self.env.cr.execute(
            "UPDATE res_partner SET create_date = %s, write_date = %s WHERE id = %s",
            ("2026-05-10 10:00:00", "2026-07-12 10:00:00", p2.id),
        )
        self.env.cr.execute(
            "UPDATE res_partner SET create_date = %s, write_date = %s WHERE id = %s",
            ("2026-05-12 10:00:00", "2026-09-18 10:00:00", p3.id),
        )
        Partner.invalidate_model(["create_date", "write_date"])

        dom = [("id", "in", [p1.id, p2.id, p3.id])]
        ret = Partner.get_cohort_data(
            date_start="create_date",
            date_stop="write_date",
            measure="__count",
            interval="month",
            domain=dom,
            mode="retention",
            timeline="forward",
        )
        self.assertEqual(len(ret["rows"]), 1)
        row = ret["rows"][0]
        self.assertEqual(row["value"], 3)
        self.assertEqual(len(row["columns"]), 16)
        # +0: p1 stops -> 2/3 = 66.7%, +1: 66.7%, +2: p2 stops -> 1/3 = 33.3%, +3: 33.3%, +4: 0%
        self.assertAlmostEqual(row["columns"][0]["percentage"], 66.7, places=1)
        self.assertAlmostEqual(row["columns"][2]["percentage"], 33.3, places=1)
        self.assertAlmostEqual(row["columns"][4]["percentage"], 0.0, places=1)
        self.assertEqual(row["columns"][0]["value"], 2)
        self.assertEqual(row["columns"][0]["churn_value"], 1)
        self.assertIn("2026", row["columns"][0]["period"])

        # Churn is exact complement
        churn = Partner.get_cohort_data(
            date_start="create_date",
            date_stop="write_date",
            measure="__count",
            interval="month",
            domain=dom,
            mode="churn",
            timeline="forward",
        )
        self.assertAlmostEqual(churn["rows"][0]["columns"][0]["percentage"], 33.3, places=1)
        self.assertAlmostEqual(churn["rows"][0]["columns"][2]["percentage"], 66.7, places=1)
        self.assertAlmostEqual(churn["rows"][0]["columns"][4]["percentage"], 100.0, places=1)

        # Weighted measure (color: 10+30+20=60; at +0 p1=10 stops -> 50/60=83.3%)
        weighted = Partner.get_cohort_data(
            date_start="create_date",
            date_stop="write_date",
            measure="color",
            interval="month",
            domain=dom,
            mode="retention",
            timeline="forward",
        )
        self.assertAlmostEqual(weighted["rows"][0]["value"], 60.0, places=2)
        self.assertAlmostEqual(weighted["rows"][0]["columns"][0]["percentage"], 83.3, places=1)
        self.assertAlmostEqual(
            weighted["avg"]["columns_avg"]["0"]["percentage"], 83.3, places=1
        )

        # Backward timeline produces 16 columns (-15..0)
        bwd = Partner.get_cohort_data(
            date_start="create_date",
            date_stop="write_date",
            measure="__count",
            interval="month",
            domain=dom,
            mode="retention",
            timeline="backward",
        )
        self.assertEqual(len(bwd["rows"][0]["columns"]), 16)
        self.assertEqual(bwd["rows"][0]["columns"][15]["value"], 2)


@tagged("post_install", "-at_install")
class TestWebCohortUIAndExport(HttpCase):
    def test_03_excel_export_endpoint_A5(self):
        self.authenticate("admin", "admin")
        payload = {
            "title": "Partners Cohort",
            "model": "res.partner",
            "interval_string": "Month",
            "measure_string": "Count",
            "date_start_string": "Created on",
            "date_stop_string": "Last Updated on",
            "timeline": "forward",
            "report": {
                "rows": [
                    {
                        "date": "May 2026",
                        "value": 5,
                        "columns": [
                            {"percentage": 80.0},
                            {"percentage": 40.0},
                            {"percentage": ""},
                        ],
                    }
                ],
                "avg": {
                    "avg_value": 5,
                    "columns_avg": {
                        "0": {"percentage": 80.0, "count": 1},
                        "1": {"percentage": 40.0, "count": 1},
                    },
                },
            },
        }
        resp = self.url_open(
            "/web/cohort/export",
            data={"data": json.dumps(payload), "csrf_token": self.csrf_token()},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            resp.headers.get("Content-Type", ""),
        )
        disp = unquote(resp.headers.get("Content-Disposition", ""))
        self.assertIn("Cohort Partners Cohort (res.partner).xlsx", disp)
        # Verify valid ZIP/XLSX magic header
        raw = io.BytesIO(resp.content).read(4)
        self.assertEqual(raw, b"PK\x03\x04")

    def test_04_cohort_headless_chrome_walkthrough_and_dark_mode(self):
        Partner = self.env["res.partner"]
        p1 = Partner.create({"name": "Cohort UI Alpha", "color": 5})
        p2 = Partner.create({"name": "Cohort UI Beta", "color": 15})
        self.env.flush_all()
        today_str = date.today().strftime("%Y-%m-%d 08:00:00")
        self.env.cr.execute(
            "UPDATE res_partner SET create_date = %s, write_date = %s WHERE id IN %s",
            (today_str, today_str, (p1.id, p2.id)),
        )
        Partner.invalidate_model(["create_date", "write_date"])

        view = self.env["ir.ui.view"].create(
            {
                "name": "test.web_cohort.ui.partner",
                "model": "res.partner",
                "type": "cohort",
                "arch": (
                    '<cohort string="Partner Cohort" date_start="create_date" '
                    'date_stop="write_date" interval="month" mode="retention"/>'
                ),
            }
        )
        action = self.env["ir.actions.act_window"].create(
            {
                "name": "Partner Cohort Probe",
                "res_model": "res.partner",
                "view_mode": "cohort,list",
                "view_id": view.id,
                "domain": [("id", "in", [p1.id, p2.id])],
                "path": "web-cohort-probe",
            }
        )

        self.browser_js(
            f"/odoo/action-{action.id}",
            """
            (async () => {
                for (const k of Object.keys(localStorage)) {
                    if (k.startsWith("scaleOf-")) localStorage.removeItem(k);
                }
                const waitFor = async (sel, ms = 15000) => {
                    const end = Date.now() + ms;
                    while (Date.now() < end) {
                        const el = document.querySelector(sel);
                        if (el) return el;
                        await new Promise((r) => setTimeout(r, 100));
                    }
                    throw new Error("Timed out waiting for " + sel);
                };
                await waitFor(".o_cohort_view .o_cohort_table");
                await waitFor(".o_cohort_measures_btn");
                await waitFor(".o_cohort_interval_btn");
                await waitFor(".o_cohort_download_btn");
                await waitFor(".o_cohort_footer_row");

                // Switch interval to Quarter and verify numeric localStorage persistence
                document.querySelector(".o_cohort_interval_btn").click();
                await waitFor(".dropdown-menu .dropdown-item");
                const qBtn = Array.from(document.querySelectorAll(".dropdown-menu .dropdown-item"))
                    .find((el) => el.textContent.trim() === "Quarter");
                if (!qBtn) throw new Error("Quarter interval option missing");
                qBtn.click();
                await new Promise((r) => setTimeout(r, 400));
                const scaleKey = Object.keys(localStorage).find(
                    (k) => /^scaleOf-viewId-\\d+$/.test(k) && localStorage.getItem(k) === "quarter"
                );
                if (!scaleKey) throw new Error("Expected quarter scaleOf-viewId-<id> persistence");

                // Verify Measures menu renders Count and excludes non-distinct many2one fields (F1)
                document.querySelector(".o_cohort_measures_btn").click();
                await waitFor(".dropdown-menu .dropdown-item");
                const mItems = Array.from(
                    document.querySelectorAll(".dropdown-menu .dropdown-item")
                );
                const mLabels = mItems.map((el) => el.textContent.trim());
                if (!mLabels.includes("Count")) {
                    throw new Error("Count option missing from Measures menu");
                }
                if (mLabels.includes("Country") || mLabels.includes("Company")) {
                    throw new Error("Unexpected non-measure M2O field in Measures: " + mLabels);
                }

                // Verify .o_cohort_body spans full content height for centered empty state (F2)
                const bodyRect = document.querySelector(".o_cohort_body").getBoundingClientRect();
                if (bodyRect.height < 250) {
                    throw new Error("Expected full-height .o_cohort_body, got " + bodyRect.height);
                }
                console.log("test successful");
            })().catch((e) => console.error(e));
            """,
            login="admin",
            timeout=90,
        )

        # Dark theme verification when web_enterprise color_scheme is available
        admin = self.env.ref("base.user_admin")
        settings = self.env["res.users.settings"]._find_or_create_for_user(admin)
        if "color_scheme" in settings._fields:
            prev_scheme = settings.color_scheme
            settings.color_scheme = "dark"
            self.addCleanup(lambda: setattr(settings, "color_scheme", prev_scheme))
            self.browser_js(
                f"/odoo/action-{action.id}",
                """
                (async () => {
                    const waitFor = async (sel, ms = 15000) => {
                        const end = Date.now() + ms;
                        while (Date.now() < end) {
                            const el = document.querySelector(sel);
                            if (el) return el;
                            await new Promise((r) => setTimeout(r, 100));
                        }
                        throw new Error("Timed out waiting for " + sel);
                    };
                    const table = await waitFor(".o_cohort_view .o_cohort_table");
                    const bg = getComputedStyle(table).backgroundColor;
                    const m = bg.match(/\\d+/g);
                    if (!m || Math.max(+m[0], +m[1], +m[2]) > 90) {
                        throw new Error("Expected dark cohort table surface, got " + bg);
                    }
                    console.log("test successful");
                })().catch((e) => console.error(e));
                """,
                login="admin",
                timeout=90,
            )
