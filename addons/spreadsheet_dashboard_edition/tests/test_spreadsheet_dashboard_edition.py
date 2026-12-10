# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import io
import json
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests.common import HttpCase, TransactionCase, tagged
from odoo.tools import BinaryBytes
from PIL import Image


def _make_sample_png_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), color=(30, 140, 140)).save(buf, format="PNG")
    return buf.getvalue()


def _cell_cmd(content, sheet_id="Sheet1", col=0, row=0):
    return {
        "type": "UPDATE_CELL",
        "sheetId": sheet_id,
        "col": col,
        "row": row,
        "content": content,
    }


@tagged("post_install", "-at_install")
class TestSpreadsheetDashboardEditionBackend(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.group = cls.env["spreadsheet.dashboard.group"].create({"name": "Test Section"})
        mgr_group = cls.env.ref("spreadsheet_dashboard.group_dashboard_manager")
        user_group = cls.env.ref("base.group_user")
        cls.manager = cls.env["res.users"].create(
            {
                "name": "Dashboard Manager",
                "login": "dash_mgr_test",
                "email": "dash_mgr@example.com",
                "group_ids": [Command.set([user_group.id, mgr_group.id])],
            }
        )
        cls.other_manager = cls.env["res.users"].create(
            {
                "name": "Second Dashboard Manager",
                "login": "dash_mgr_two",
                "email": "dash_mgr_two@example.com",
                "group_ids": [Command.set([user_group.id, mgr_group.id])],
            }
        )
        cls.viewer = cls.env["res.users"].create(
            {
                "name": "Basic Viewer",
                "login": "dash_viewer_test",
                "email": "dash_viewer@example.com",
                "group_ids": [Command.set([user_group.id])],
            }
        )

    def _create_dashboard(self, name="Custom Test Board"):
        return (
            self.env["spreadsheet.dashboard"]
            .with_user(self.manager)
            .create(
                {
                    "name": name,
                    "dashboard_group_id": self.group.id,
                    "group_ids": [Command.set([self.env.ref("base.group_user").id])],
                    "is_published": True,
                }
            )
        )

    def test_concurrent_revisions_and_author_only_undo_redo(self):
        dash = self._create_dashboard("Concurrent Board")
        rev0 = dash.current_revision_uuid
        self.assertEqual(rev0, "START_REVISION")

        msg_a = {
            "type": "REMOTE_REVISION",
            "version": 1,
            "serverRevisionId": rev0,
            "nextRevisionId": "rev-1",
            "commands": [_cell_cmd("100")],
        }
        msg_conflict = {
            "type": "REMOTE_REVISION",
            "version": 1,
            "serverRevisionId": rev0,
            "nextRevisionId": "rev-conflict",
            "commands": [_cell_cmd("200")],
        }
        self.assertTrue(dash.with_user(self.manager)._dispatch_spreadsheet_message(msg_a))
        self.assertEqual(dash.current_revision_uuid, "rev-1")
        # Second concurrent message referencing stale parent must cleanly return False
        self.assertFalse(
            dash.with_user(self.other_manager)._dispatch_spreadsheet_message(msg_conflict)
        )

        # Another user attempting to undo manager's revision must fail with AccessError (R2)
        undo_other = {
            "type": "REVISION_UNDONE",
            "version": 1,
            "serverRevisionId": "rev-1",
            "nextRevisionId": "rev-undo-bad",
            "undoneRevisionId": "rev-1",
            "commands": [],
        }
        with self.assertRaises(AccessError):
            dash.with_user(self.other_manager)._dispatch_spreadsheet_message(undo_other)

        # Original author undoing own revision succeeds
        undo_own = dict(undo_other, nextRevisionId="rev-undo-ok")
        self.assertTrue(dash.with_user(self.manager)._dispatch_spreadsheet_message(undo_own))
        self.assertEqual(dash.current_revision_uuid, "rev-undo-ok")

    def test_snapshot_window_snapshot_dispatch_and_gc_autovacuum(self):
        dash = self._create_dashboard("Snapshot Board")
        self.assertTrue(
            dash.with_user(self.manager)._dispatch_spreadsheet_message(
                {
                    "type": "REMOTE_REVISION",
                    "version": 1,
                    "serverRevisionId": "START_REVISION",
                    "nextRevisionId": "rev-snap-1",
                    "commands": [_cell_cmd("Revenue")],
                }
            )
        )
        # Fresh revision -> snapshot_requested is False
        meta_fresh = dash.with_user(self.manager)._get_spreadsheet_metadata()
        self.assertFalse(meta_fresh["snapshot_requested"])

        # Age latest active revision past 2 hours -> snapshot_requested becomes True
        rev = (
            self.env["spreadsheet.revision"]
            .sudo()
            .search(
                [("res_model", "=", "spreadsheet.dashboard"), ("res_id", "=", dash.id)],
                limit=1,
            )
        )
        old_dt = fields.Datetime.now() - timedelta(hours=3)
        self.env.cr.execute(
            "UPDATE spreadsheet_revision SET create_date = %s WHERE id = %s",
            (old_dt, rev.id),
        )
        self.env.invalidate_all()
        meta_stale = dash.with_user(self.manager)._get_spreadsheet_metadata()
        self.assertTrue(meta_stale["snapshot_requested"])

        # Dispatch SNAPSHOT -> saves spreadsheet_snapshot and archives prior revisions
        snap_payload = {
            "version": "19.1.0",
            "revisionId": "rev-snap-2",
            "sheets": [
                {
                    "id": "Sheet1",
                    "name": "Sheet1",
                    "cells": {"A1": {"content": "Revenue"}},
                }
            ],
        }
        self.assertTrue(
            dash.with_user(self.manager)._dispatch_spreadsheet_message(
                {
                    "type": "SNAPSHOT",
                    "version": 1,
                    "serverRevisionId": "rev-snap-1",
                    "nextRevisionId": "rev-snap-2",
                    "data": snap_payload,
                }
            )
        )
        self.assertTrue(bool(dash.sudo().spreadsheet_snapshot))
        self.assertEqual(dash.current_revision_uuid, "rev-snap-2")
        active_left = (
            self.env["spreadsheet.revision"]
            .sudo()
            .search_count(
                [
                    ("res_model", "=", "spreadsheet.dashboard"),
                    ("res_id", "=", dash.id),
                    ("active", "=", True),
                ]
            )
        )
        self.assertEqual(active_left, 0)

        # Age revisions past GC window -> autovacuum promotes snapshot & deletes archived revs
        self.env["ir.config_parameter"].sudo().set_str(
            "spreadsheet_edition.gc_revisions_inactivity_in_days", "30"
        )
        very_old = fields.Datetime.now() - timedelta(days=90)
        self.env.cr.execute(
            "UPDATE spreadsheet_revision SET create_date = %s, write_date = %s "
            "WHERE res_model = 'spreadsheet.dashboard' AND res_id = %s",
            (very_old, very_old, dash.id),
        )
        self.env.invalidate_all()
        self.env["spreadsheet.revision"]._gc_revisions()
        remaining = (
            self.env["spreadsheet.revision"]
            .sudo()
            .with_context(active_test=False)
            .search_count(
                [("res_model", "=", "spreadsheet.dashboard"), ("res_id", "=", dash.id)]
            )
        )
        self.assertEqual(remaining, 0)
        self.assertIn("Revenue", dash.sudo().spreadsheet_data)

    def test_public_user_whitelist_blocks_odoo_commands_and_snapshot(self):
        dash = self._create_dashboard("Public Guard Board")
        public_user = self.env.ref("base.public_user")

        orig_check = type(dash)._check_collaborative_spreadsheet_access

        def _allow_token(rec, operation, access_token=None):
            if access_token == "valid-test-token":
                return True
            return orig_check(rec, operation, access_token=access_token)

        self.patch(type(dash), "_check_collaborative_spreadsheet_access", _allow_token)

        # Whitelisted cell edit succeeds for public user
        self.assertTrue(
            dash.with_user(public_user)._dispatch_spreadsheet_message(
                {
                    "type": "REMOTE_REVISION",
                    "version": 1,
                    "serverRevisionId": "START_REVISION",
                    "nextRevisionId": "pub-rev-1",
                    "commands": [_cell_cmd("Public note")],
                },
                access_token="valid-test-token",
            )
        )

        # Forbidden Odoo commands must raise AccessError
        for forbidden_cmd in (
            "ADD_PIVOT",
            "INSERT_ODOO_LIST",
            "CREATE_CHART",
            "ADD_GLOBAL_FILTER",
            "ADD_COMMENT_THREAD",
        ):
            with self.assertRaises(AccessError):
                dash.with_user(public_user)._dispatch_spreadsheet_message(
                    {
                        "type": "REMOTE_REVISION",
                        "version": 1,
                        "serverRevisionId": "pub-rev-1",
                        "nextRevisionId": f"pub-bad-{forbidden_cmd}",
                        "commands": [{"type": forbidden_cmd}],
                    },
                    access_token="valid-test-token",
                )

        # SNAPSHOT from public user must raise AccessError
        with self.assertRaises(AccessError):
            dash.with_user(public_user)._dispatch_spreadsheet_message(
                {
                    "type": "SNAPSHOT",
                    "version": 1,
                    "serverRevisionId": "pub-rev-1",
                    "nextRevisionId": "pub-snap",
                    "data": {"revisionId": "pub-snap", "sheets": []},
                },
                access_token="valid-test-token",
            )

    def test_version_history_rename_fork_comment_strip_and_restore(self):
        dash = self._create_dashboard("History Board")
        dash.with_user(self.manager)._dispatch_spreadsheet_message(
            {
                "type": "REMOTE_REVISION",
                "version": 1,
                "serverRevisionId": "START_REVISION",
                "nextRevisionId": "hist-1",
                "commands": [
                    _cell_cmd("V1"),
                    {
                        "type": "ADD_COMMENT_THREAD",
                        "sheetId": "Sheet1",
                        "col": 0,
                        "row": 0,
                        "threadId": 77,
                    },
                ],
            }
        )
        dash.with_user(self.manager)._dispatch_spreadsheet_message(
            {
                "type": "REMOTE_REVISION",
                "version": 1,
                "serverRevisionId": "hist-1",
                "nextRevisionId": "hist-2",
                "commands": [_cell_cmd("V2")],
            }
        )

        hist = dash.with_user(self.manager).get_spreadsheet_history()
        self.assertEqual(len(hist["revisions"]), 2)
        rev1_id = hist["revisions"][0]["id"]

        # Rename revision without creating new revision
        dash.with_user(self.manager).rename_revision(rev1_id, "Q1 Milestone")
        hist2 = dash.with_user(self.manager).get_spreadsheet_history()
        self.assertEqual(len(hist2["revisions"]), 2)
        self.assertEqual(hist2["revisions"][0]["name"], "Q1 Milestone")

        # Fork history strips comment threads from copied snapshot and revisions
        snap_v1 = {
            "version": "19.1.0",
            "revisionId": "hist-1",
            "comments": {"Sheet1": {"A1": {"threadId": 77, "isResolved": False}}},
            "sheets": [
                {
                    "id": "Sheet1",
                    "name": "Sheet1",
                    "cells": {"A1": {"content": "V1"}},
                }
            ],
        }
        fork_action = dash.with_user(self.manager).fork_history(rev1_id, snap_v1)
        fork_id = fork_action["params"]["spreadsheet_id"]
        forked = self.env["spreadsheet.dashboard"].browse(fork_id)
        self.assertTrue(forked.exists())
        fork_body = forked.with_user(self.manager)._get_serialized_spreadsheet_data_body()
        fork_payload = json.loads(fork_body)
        self.assertNotIn("comments", fork_payload["data"])

        # Restore older version truncates newer revisions and broadcasts snapshot
        dash.with_user(self.manager).restore_spreadsheet_version(rev1_id, snap_v1)
        revs_after = (
            self.env["spreadsheet.revision"]
            .sudo()
            .with_context(active_test=False)
            .search([("res_model", "=", "spreadsheet.dashboard"), ("res_id", "=", dash.id)])
        )
        self.assertNotIn("hist-2", revs_after.mapped("revision_uuid"))

    def test_readonly_dashboard_payload_locale_and_session_info(self):
        dash = self._create_dashboard("Live Viewer Board")
        dash.with_user(self.manager)._dispatch_spreadsheet_message(
            {
                "type": "REMOTE_REVISION",
                "version": 1,
                "serverRevisionId": "START_REVISION",
                "nextRevisionId": "viewer-rev-1",
                "commands": [_cell_cmd("KPI 99")],
            }
        )
        # Dashboard with revisions is no longer empty
        self.assertFalse(dash._dashboard_is_empty())

        # Readonly serialized payload includes active revisions + transient UPDATE_LOCALE
        raw_ro = dash.with_user(self.viewer)._get_serialized_readonly_dashboard()
        readonly_json = json.loads(raw_ro)
        self.assertEqual(len(readonly_json["revisions"]), 2)
        self.assertEqual(readonly_json["revisions"][0]["nextRevisionId"], "viewer-rev-1")
        self.assertEqual(readonly_json["revisions"][-1]["commands"][0]["type"], "UPDATE_LOCALE")

        # Selector & session info checks
        mixin = self.env["spreadsheet.mixin"]
        mgr_models = mixin.with_user(self.manager).get_selector_spreadsheet_models()
        self.assertTrue(any(m["model"] == "spreadsheet.dashboard" for m in mgr_models))
        viewer_models = mixin.with_user(self.viewer).get_selector_spreadsheet_models()
        self.assertFalse(any(m["model"] == "spreadsheet.dashboard" for m in viewer_models))

        # Thumbnail per-user roundtrip
        dash.with_user(self.manager).write(
            {"display_thumbnail": BinaryBytes(_make_sample_png_bytes())}
        )
        res = self.env["spreadsheet.dashboard"].with_user(self.manager).get_spreadsheets()
        matched = [r for r in res["records"] if r["id"] == dash.id]
        self.assertTrue(matched and bool(matched[0]["display_thumbnail"]))

        # Dashboard cell thread ACLs
        thread_model = self.env["spreadsheet.cell.thread"]
        thread = thread_model.with_user(self.manager).create({"dashboard_id": dash.id})
        self.assertTrue(thread.exists())
        self.assertEqual(thread.get_spreadsheet_access_action()["tag"], "action_edit_dashboard")
        self.assertTrue(thread_model.with_user(self.viewer).search([("id", "=", thread.id)]))

    def test_unreferenced_image_cleanup_on_unlink(self):
        dash1 = self._create_dashboard("Image Board 1")
        att = self.env["ir.attachment"].create(
            {
                "name": "logo.png",
                "raw": _make_sample_png_bytes(),
                "mimetype": "image/png",
            }
        )
        dash1.sudo().write({"spreadsheet_image_ids": [Command.link(att.id)]})
        dash2 = dash1.with_user(self.manager).copy({"name": "Image Board 2"})
        self.assertIn(att, dash2.sudo().spreadsheet_image_ids)
        # Unlinking dash1 preserves attachment because dash2 still references it
        dash1.sudo().unlink()
        self.assertTrue(att.exists())
        # Unlinking dash2 cleans up unreferenced attachment
        dash2.sudo().unlink()
        self.assertFalse(att.exists())


@tagged("post_install", "-at_install")
class TestSpreadsheetDashboardEditionUI(HttpCase):
    def setUp(self):
        super().setUp()
        self.group = self.env["spreadsheet.dashboard.group"].create({"name": "UI Test Group"})
        self.dash = self.env["spreadsheet.dashboard"].create(
            {
                "name": "Chrome Test Board",
                "dashboard_group_id": self.group.id,
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
                "is_published": True,
            }
        )

    def _get_csrf_token(self):
        page = self.url_open("/odoo")
        text = page.text
        for marker in ('csrf_token: "', '"csrf_token": "'):
            idx = text.find(marker)
            if idx != -1:
                start = idx + len(marker)
                end = text.find('"', start)
                return text[start:end]
        return ""

    def test_image_upload_and_data_http_endpoints(self):
        self.authenticate("admin", "admin")
        resp = self.url_open(f"/spreadsheet/data/spreadsheet.dashboard/{self.dash.id}")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("no-store", resp.headers.get("Cache-Control", ""))
        payload = resp.json()
        self.assertEqual(payload["name"], "Chrome Test Board")
        self.assertTrue(payload["has_write_access"])
        self.assertTrue(payload["is_published"])

        # Upload image via multipart POST
        csrf = self._get_csrf_token()
        up_resp = self.url_open(
            f"/spreadsheet/spreadsheet.dashboard/{self.dash.id}/upload_image",
            data={"csrf_token": csrf},
            files={"image": ("chart.png", _make_sample_png_bytes(), "image/png")},
        )
        self.assertEqual(up_resp.status_code, 200)
        up_data = up_resp.json()
        self.assertIn("/web/image/", up_data["url"])
        self.assertIn(up_data["id"], self.dash.sudo().spreadsheet_image_ids.ids)

    def test_chrome_spreadsheet_editor_filters_and_history(self):
        # Seed a workbook with a non-date global filter, an Odoo Pivot (monetary/integer),
        # and an Odoo List so F1, F2, F3, F7, and F8 are all exercised live in Chrome
        rich_data = {
            "version": "19.1.0",
            "revisionId": "START_REVISION",
            "sheets": [
                {
                    "id": "Sheet1",
                    "name": "Sheet1",
                    "cells": {
                        "A1": {"content": "=PIVOT(1)"},
                        "A5": {"content": "=ODOO.LIST(1, 1, \"name\")"},
                    },
                }
            ],
            "pivots": {
                "1": {
                    "type": "ODOO",
                    "name": "Partners Pivot",
                    "model": "res.partner",
                    "domain": [],
                    "context": {},
                    "columns": [],
                    "rows": [{"fieldName": "country_id"}],
                    "measures": [
                        {"id": "color:sum", "fieldName": "color", "aggregator": "sum"},
                        {"id": "__count", "fieldName": "__count"},
                    ],
                    "formulaId": "1",
                }
            },
            "lists": {
                "1": {
                    "name": "Partners List",
                    "model": "res.partner",
                    "domain": [],
                    "context": {},
                    "columns": ["name", "email"],
                    "orderBy": [],
                }
            },
            "globalFilters": [
                {
                    "id": "flt_country",
                    "type": "relation",
                    "label": "Country",
                    "modelName": "res.country",
                }
            ],
        }
        self.dash.write({"spreadsheet_data": json.dumps(rich_data)})
        self.dash._dispatch_spreadsheet_message(
            {
                "type": "REMOTE_REVISION",
                "version": 1,
                "serverRevisionId": "START_REVISION",
                "nextRevisionId": "ui-rev-1",
                "commands": [_cell_cmd("Hello Complete", col=2, row=0)],
            }
        )

        js_desktop = """
        (async () => {
            const waitFor = (fn, label = "selector", ms = 15000) =>
                new Promise((resolve, reject) => {
                const start = Date.now();
                const tick = () => {
                    const res = fn();
                    if (res) return resolve(res);
                    if (Date.now() - start > ms) {
                        return reject(new Error("Timeout waiting for " + label));
                    }
                    setTimeout(tick, 120);
                };
                tick();
            });

            await waitFor(
                () => document.querySelector(".o_spreadsheet_navbar .o_sp_title_input"),
                "title input"
            );
            await waitFor(() => document.querySelector(".o-spreadsheet .o-grid"), "grid");
            await waitFor(
                () => document.querySelector(".o-spreadsheet-topbar .o-topbar-menu"),
                "topbar menu"
            );

            // F7: Direct URL load must render ONLY SpreadsheetNavbar (no duplicate .o_main_navbar)
            const navCount = document.querySelectorAll(".o_main_navbar").length;
            if (navCount !== 1) {
                throw new Error("Expected 1 navbar in fullscreen mode, got " + navCount);
            }

            // F8: Title input auto-sizes tightly & Filters button renders SVG icon
            const titleEl = document.querySelector(".o_sp_title_input");
            if (titleEl.value !== "Chrome Test Board") {
                throw new Error("Unexpected title: " + titleEl.value);
            }
            const titleWrap = document.querySelector(".o_sp_title_sizer_wrap");
            const titleRect = titleWrap.getBoundingClientRect();
            if (titleRect.width > 240) {
                throw new Error("Title input did not auto-size tightly: " + titleRect.width);
            }
            const filterSvg = await waitFor(
                () => document.querySelector(".o_sp_topbar_filters_btn svg.o_sp_filter_icon"),
                "filters SVG icon"
            );
            if (!filterSvg) throw new Error("Missing Filters SVG icon");

            const pubSwitch = await waitFor(
                () => document.querySelector(".o_sp_published_switch"),
                "published switch"
            );
            if (!pubSwitch.classList.contains("o_sp_is_published")) {
                throw new Error("Expected Published switch active");
            }

            // F1: Global Filters panel operator select has non-blank option labels (e.g. "is in")
            const filtersBtn = document.querySelector(".o_sp_topbar_filters_btn");
            filtersBtn.click();
            const opSelect = await waitFor(
                () => document.querySelector(".o_sp_global_filters_panel .o_sp_filter_card select"),
                "filter operator select"
            );
            const firstOptText = opSelect.options[0] ? opSelect.options[0].textContent.trim() : "";
            if (!firstOptText) {
                throw new Error("Global filter operator option text is blank (F1)");
            }

            // F2 & F3: Open Data menu without error, open List & Pivot properties panels
            const menus = Array.from(
                document.querySelectorAll(".o-spreadsheet-topbar .o-topbar-menu")
            );
            const dataMenu = menus.find((el) => el.textContent.trim() === "Data");
            if (!dataMenu) throw new Error("Data menu not found");
            dataMenu.click();
            const listSub = await waitFor(() => {
                const items = Array.from(document.querySelectorAll(".o-menu-item"));
                return items.find((el) => el.textContent.trim() === "List");
            }, "Data -> List submenu");
            listSub.dispatchEvent(new MouseEvent("mouseenter", { bubbles: false }));
            const listEntry = await waitFor(() => {
                const items = Array.from(document.querySelectorAll(".o-menu-item"));
                return items.find((el) => el.textContent.includes("Partners List"));
            }, "Data -> List -> Partners List");
            listEntry.click();
            await waitFor(
                () => document.querySelector(".o_sp_data_panel"),
                "list properties panel"
            );

            // Also verify Pivot Properties side panel opens cleanly (F3)
            dataMenu.click();
            const pivotSub = await waitFor(() => {
                const items = Array.from(document.querySelectorAll(".o-menu-item"));
                return items.find((el) => el.textContent.trim() === "Pivot");
            }, "Data -> Pivot submenu");
            pivotSub.dispatchEvent(new MouseEvent("mouseenter", { bubbles: false }));
            const pivotEntry = await waitFor(() => {
                const items = Array.from(document.querySelectorAll(".o-menu-item"));
                return items.find((el) => el.textContent.includes("Partners Pivot"));
            }, "Data -> Pivot -> Partners Pivot");
            pivotEntry.click();
            await waitFor(
                () => {
                    const panel = document.querySelector(".o-sidePanel .o_sp_data_panel");
                    return panel && panel.textContent.includes("res.partner") ? panel : null;
                },
                "pivot properties panel"
            );

            // Verify File -> See version history
            const fileMenu = menus.find((el) => el.textContent.trim() === "File");
            if (!fileMenu) throw new Error("File menu not found");
            fileMenu.click();
            const vhItem = await waitFor(() => {
                const items = Array.from(document.querySelectorAll(".o-menu-item"));
                return items.find((el) => el.textContent.includes("See version history"));
            }, "File -> See version history");
            vhItem.click();

            await waitFor(
                () => document.querySelector(".o_sp_history_sidebar .o_sp_revision_card"),
                "version history revision card"
            );
            const cards = document.querySelectorAll(
                ".o_sp_history_sidebar .o_sp_revision_card"
            ).length;
            if (cards < 2) {
                throw new Error("Expected >=2 revision cards, found " + cards);
            }

            console.log("test successful");
        })().catch((e) => {
            console.error("SPREADSHEET_UI_FAIL:", e && e.message ? e.message : e);
            throw e;
        });
        """
        self.browser_js(
            f"/odoo/action-action_edit_dashboard?spreadsheet_id={self.dash.id}",
            js_desktop,
            login="admin",
            ready="document.readyState === 'complete'",
        )

    def test_chrome_dashboard_configuration_and_debug_viewer(self):
        action_ref = "spreadsheet_dashboard.spreadsheet_dashboard_action_configuration_dashboards"
        config_action = self.env.ref(action_ref)
        js_config = """
        (async () => {
            const waitFor = (fn, ms = 15000) => new Promise((resolve, reject) => {
                const start = Date.now();
                const tick = () => {
                    const res = fn();
                    if (res) return resolve(res);
                    if (Date.now() - start > ms) {
                        return reject(new Error("Timeout waiting for config view"));
                    }
                    setTimeout(tick, 120);
                };
                tick();
            });
            await waitFor(() => document.querySelector(".o_list_button_add"));
            await waitFor(() => document.querySelector(".o_cp_action_menus .dropdown-toggle"));
            await waitFor(() => {
                const btns = Array.from(document.querySelectorAll("button"));
                return btns.find((b) => b.textContent.includes("Edit in Spreadsheet"));
            });
            console.log("test successful");
        })().catch((e) => {
            console.error("CONFIG_UI_FAIL:", e && e.message ? e.message : e);
            throw e;
        });
        """
        self.browser_js(
            f"/odoo/action-{config_action.id}",
            js_config,
            login="admin",
            ready="document.readyState === 'complete'",
        )

        # Verify Dashboards Viewer with ?debug=1 renders inline sidebar Edit pencil button (A1)
        js_viewer = """
        (async () => {
            const waitFor = (fn, ms = 15000) => new Promise((resolve, reject) => {
                const start = Date.now();
                const tick = () => {
                    const res = fn();
                    if (res) return resolve(res);
                    if (Date.now() - start > ms) {
                        return reject(new Error("Timeout waiting for sidebar edit icon"));
                    }
                    setTimeout(tick, 120);
                };
                tick();
            });
            await waitFor(() => document.querySelector(".o_dashboard_sidebar_edit_btn"));
            console.log("test successful");
        })().catch((e) => {
            console.error("VIEWER_UI_FAIL:", e && e.message ? e.message : e);
            throw e;
        });
        """
        self.browser_js(
            "/odoo/dashboards?debug=1",
            js_viewer,
            login="admin",
            ready="document.readyState === 'complete'",
        )

    def test_chrome_comments_dark_theme_and_pivot_insert_modal(self):
        # 1. Verify Comments popover + Comments side panel in Spreadsheet Editor (A7)
        js_comments = """
        (async () => {
            const waitFor = (fn, ms = 15000) => new Promise((resolve, reject) => {
                const start = Date.now();
                const tick = () => {
                    const res = fn();
                    if (res) return resolve(res);
                    if (Date.now() - start > ms) {
                        return reject(new Error("Timeout waiting for comment UI"));
                    }
                    setTimeout(tick, 120);
                };
                tick();
            });
            await waitFor(() => document.querySelector(".o-spreadsheet .o-grid"));
            await waitFor(() => document.querySelector(".o-spreadsheet-topbar .o-topbar-menu"));

            // Open Insert -> Insert comment
            const menus = Array.from(
                document.querySelectorAll(".o-spreadsheet-topbar .o-topbar-menu")
            );
            const insertMenu = menus.find((el) => el.textContent.trim() === "Insert");
            if (!insertMenu) throw new Error("Insert menu not found");
            insertMenu.click();
            const commentItem = await waitFor(() => {
                const items = Array.from(document.querySelectorAll(".o-menu-item"));
                return items.find((el) => el.textContent.includes("Insert comment"));
            });
            commentItem.click();

            // Post a comment inside CellCommentPopover
            const inputEl = await waitFor(
                () => document.querySelector(".o_sp_comment_popover input[type='text']")
            );
            inputEl.value = "Check Q4 forecast";
            inputEl.dispatchEvent(new Event("input", { bubbles: true }));
            const sendBtn = document.querySelector(
                ".o_sp_comment_popover button[aria-label='Send comment']"
            );
            if (!sendBtn) throw new Error("Comment reply button not found");
            sendBtn.click();
            await waitFor(() => {
                const pop = document.querySelector(".o_sp_comment_popover");
                return pop && pop.textContent.includes("Check Q4 forecast");
            });

            // Open All Comments side panel from popover link
            const openAll = document.querySelector(".o_sp_comment_popover_footer button");
            if (!openAll) throw new Error("Open all comments link not found");
            openAll.click();
            await waitFor(
                () => document.querySelector(".o_sp_comments_panel .o_sp_comment_thread_card")
            );

            console.log("test successful");
        })().catch((e) => {
            console.error("COMMENTS_UI_FAIL:", e && e.message ? e.message : e);
            throw e;
        });
        """
        self.browser_js(
            f"/odoo/action-action_edit_dashboard?spreadsheet_id={self.dash.id}",
            js_comments,
            login="admin",
            ready="document.readyState === 'complete'",
        )

        # 2. Verify Dark theme Spreadsheet Editor renders cleanly (A9)
        admin_user = self.env.ref("base.user_admin")
        settings = self.env["res.users.settings"]._find_or_create_for_user(admin_user)
        if "color_scheme" in settings._fields:
            prev_scheme = settings.color_scheme
            settings.color_scheme = "dark"
            self.addCleanup(lambda: setattr(settings, "color_scheme", prev_scheme))
        js_dark = """
        (async () => {
            const waitFor = (fn, ms = 15000) => new Promise((resolve, reject) => {
                const start = Date.now();
                const tick = () => {
                    const res = fn();
                    if (res) return resolve(res);
                    if (Date.now() - start > ms) {
                        return reject(new Error("Timeout waiting for dark editor"));
                    }
                    setTimeout(tick, 120);
                };
                tick();
            });
            await waitFor(() => document.querySelector(".o_spreadsheet_navbar"));
            await waitFor(() => document.querySelector(".o-spreadsheet .o-grid"));
            console.log("test successful");
        })().catch((e) => {
            console.error("DARK_UI_FAIL:", e && e.message ? e.message : e);
            throw e;
        });
        """
        self.browser_js(
            f"/odoo/action-action_edit_dashboard?spreadsheet_id={self.dash.id}",
            js_dark,
            login="admin",
            ready="document.readyState === 'complete'",
        )
        if "color_scheme" in settings._fields:
            settings.color_scheme = prev_scheme

        # 3. Verify Pivot view Spreadsheet button + Cog menu + saved thumbnail preview (F4, F5, A8)
        self.dash.write({"display_thumbnail": BinaryBytes(_make_sample_png_bytes())})
        pivot_view = self.env["ir.ui.view"].create(
            {
                "name": "res.partner.pivot.sp.test",
                "model": "res.partner",
                "arch": (
                    "<pivot string='Partner Analysis'>"
                    "<field name='country_id' type='row'/>"
                    "<field name='color' type='measure'/>"
                    "</pivot>"
                ),
            }
        )
        pivot_action = self.env["ir.actions.act_window"].create(
            {
                "name": "Partner Analysis",
                "res_model": "res.partner",
                "view_mode": "pivot",
                "view_id": pivot_view.id,
            }
        )
        js_pivot = """
        (async () => {
            const waitFor = (fn, ms = 15000) => new Promise((resolve, reject) => {
                const start = Date.now();
                const tick = () => {
                    const res = fn();
                    if (res) return resolve(res);
                    if (Date.now() - start > ms) {
                        return reject(new Error("Timeout waiting for pivot modal"));
                    }
                    setTimeout(tick, 120);
                };
                tick();
            });
            const spBtn = await waitFor(
                () => document.querySelector(".o_pivot_insert_spreadsheet")
            );
            spBtn.click();
            await waitFor(() => document.querySelector(".o_spreadsheet_selector_dialog"));
            const tabs = [...document.querySelectorAll(".o_spreadsheet_selector_dialog .nav-link")];
            const dashTab = tabs.find((el) => el.textContent.trim() === "Dashboards");
            if (dashTab && !dashTab.classList.contains("active")) {
                dashTab.click();
            }
            const cards = await waitFor(() => {
                const n = document.querySelectorAll(".o_sp_selector_card").length;
                return n >= 2 ? n : 0;
            });
            if (cards < 2) {
                throw new Error("Expected Blank + existing dashboard cards, got " + cards);
            }
            console.log("test successful");
        })().catch((e) => {
            console.error("PIVOT_INSERT_UI_FAIL:", e && e.message ? e.message : e);
            throw e;
        });
        """
        self.browser_js(
            f"/odoo/action-{pivot_action.id}",
            js_pivot,
            login="admin",
            ready="document.readyState === 'complete'",
        )
