# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json

from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteSpreadsheet(TransactionCase):
    def test_workbook_lifecycle_snapshot_template_and_dashboard_publish(self):
        folder = self.env["complete.spreadsheet.folder"].create({"name": "Finance"})
        sheet = self.env["complete.spreadsheet"].create({
            "name": "Q4 Budget",
            "folder_id": folder.id,
            "is_template": True,
        })
        self.assertEqual(folder.spreadsheet_count, 1)

        # Insert live Odoo records into sheet
        p1 = self.env["res.partner"].create({"name": "Sheet Customer Alpha", "city": "Istanbul"})
        p2 = self.env["res.partner"].create({"name": "Sheet Customer Beta", "city": "Izmir"})
        inserted = sheet.action_insert_model_snapshot(
            "res.partner",
            domain=[("id", "in", [p1.id, p2.id])],
            field_names=["name", "city"],
            sheet_name="Customers",
        )
        self.assertEqual(inserted, 2)
        self.assertEqual(sheet.revision_count, 2)

        payload = sheet.get_editor_payload()
        self.assertEqual(payload["name"], "Q4 Budget")
        sheet0 = payload["snapshot"]["sheets"][0]
        self.assertEqual(sheet0["name"], "Customers")
        self.assertEqual(sheet0["cells"]["A4"], "=COUNTA(A2:A3)")

        # Publish to native Odoo Dashboards and verify update is idempotent
        pub1 = sheet.action_publish_to_dashboard()
        self.assertTrue(sheet.dashboard_id)
        self.assertEqual(pub1["id"], sheet.dashboard_id.id)
        dash_json = json.loads(sheet.dashboard_id._get_serialized_readonly_dashboard())
        self.assertEqual(dash_json["snapshot"]["sheets"][0]["name"], "Customers")

        sheet.save_editor_snapshot(payload["snapshot"], name="Q4 Final Budget")
        self.assertEqual(sheet.name, "Q4 Final Budget")
        self.assertEqual(sheet.revision_count, 3)
        pub2 = sheet.action_publish_to_dashboard()
        self.assertEqual(pub2["id"], pub1["id"])
        self.assertEqual(sheet.dashboard_id.name, "Q4 Final Budget")

        # Create workbook from template
        action = sheet.action_create_from_template()
        self.assertEqual(action["tag"], "complete_spreadsheet_editor")
        cloned = self.env["complete.spreadsheet"].browse(action["params"]["spreadsheet_id"])
        self.assertTrue(cloned.exists())
        self.assertFalse(cloned.is_template)


@tagged("post_install", "-at_install")
class TestCompleteSpreadsheetUI(HttpCase):
    def test_spreadsheet_editor_renders_and_saves_in_browser(self):
        sheet = self.env["complete.spreadsheet"].create({"name": "Browser Sheet Initial"})
        self.browser_js(
            f"/odoo/complete.spreadsheet/{sheet.id}",
            """
            (async () => {
                const waitFor = async (fn, msg, ms = 25000) => {
                    const end = Date.now() + ms;
                    while (Date.now() < end) {
                        const res = fn();
                        if (res) return res;
                        await new Promise((r) => setTimeout(r, 100));
                    }
                    throw new Error("Timeout: " + msg);
                };
                try {
                    const openBtn = await waitFor(
                        () => document.querySelector("button[name='action_open_editor']"),
                        "Open Editor button"
                    );
                    openBtn.click();
                    await waitFor(
                        () => document.querySelector(
                            ".o_complete_spreadsheet_editor .o-spreadsheet"
                        ),
                        "o-spreadsheet mounted"
                    );
                    const titleInput = await waitFor(
                        () => document.querySelector(".o_complete_spreadsheet_title"),
                        "title input"
                    );
                    titleInput.value = "Browser Sheet Saved";
                    titleInput.dispatchEvent(new Event("input", { bubbles: true }));
                    const saveBtn = document.querySelector(".o_spreadsheet_save");
                    saveBtn.click();
                    await waitFor(
                        () => {
                            const rev = document.querySelector(".o_spreadsheet_rev");
                            return rev && rev.textContent.trim() === "v2";
                        },
                        "revision v2 badge"
                    );
                    console.log("test successful");
                } catch (err) {
                    console.error(err.message || String(err));
                }
            })();
            """,
            ready="!!document.querySelector('.o_form_view')",
            login="admin",
        )
        sheet.invalidate_recordset()
        self.assertEqual(sheet.name, "Browser Sheet Saved")
        self.assertEqual(sheet.revision_count, 2)
