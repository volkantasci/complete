# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
# ruff: noqa: E501
"""Acceptance scenario A8: Settings opens the database form with the list pager."""

from odoo import Command
from odoo.tests import HttpCase, tagged

WAIT_JS = """
const waitFor = (predicate, label, timeoutMs = 20000) =>
    new Promise((resolve, reject) => {
        const started = Date.now();
        const poll = () => {
            let val = null;
            try { val = predicate(); } catch (err) { val = null; }
            if (val) return resolve(val);
            if (Date.now() - started > timeoutMs) {
                return reject(new Error("Timed out waiting for: " + label));
            }
            setTimeout(poll, 120);
        };
        poll();
    });
const formName = () => {
    const el = document.querySelector(".o_form_view [name=name]");
    if (!el) return "";
    const input = el.querySelector("input, textarea");
    if (input) return input.value || "";
    return el.textContent || "";
};
"""


@tagged("post_install", "-at_install")
class TestDatabasesUI(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = cls.env.ref("base.user_admin")
        cls.admin.write({"tour_enabled": False})
        cls.fidu = cls.env["project.project"].sudo().create({
            "name": "Fidu Client",
            "sequence": 10,
            "database_hosting": "premise",
            "database_url": "https://fidu.example",
        })
        cls.other = cls.env["project.project"].sudo().create({
            "name": "Other Client",
            "sequence": 20,
            "database_hosting": "premise",
            "database_url": "https://other.example",
        })
        cls.db_user = cls.env["res.users"].with_context(
            no_reset_password=True, tracking_disable=True
        ).create({
            "name": "A8 Database User",
            "login": "a8.db.user",
            "password": "a8.db.user",
            "email": "a8.db.user@example.com",
            "company_id": cls.env.company.id,
            "company_ids": [Command.set([cls.env.company.id])],
            "group_ids": [Command.set([
                cls.env.ref("databases.group_databases_user").id,
                cls.env.ref("base.group_user").id,
            ])],
        })
        cls.env["databases.user"].sudo().create({
            "project_id": cls.fidu.id,
            "name": cls.db_user.name,
            "login": cls.db_user.login,
        })

    def _list_url(self):
        action = self.env.ref("databases.action_view_databases_all")
        return f"/odoo/action-{action.id}"

    def test_a8_settings_form_pager_tour(self):
        self.start_tour(
            self._list_url(), "databases_a8_settings_list_pager", login="admin", timeout=120
        )

    def test_a8_settings_new_window_and_anchor_prevention(self):
        fidu_id = self.fidu.id
        self.browser_js(
            self._list_url(),
            """
            (async () => {
                __WAIT__
                await waitFor(() => document.querySelectorAll(".o_databases_project_list .o_data_row").length === 2, "two database rows");
                const rows = [...document.querySelectorAll(".o_databases_project_list .o_data_row")];
                if (!(rows[0].textContent.includes("Fidu Client") && rows[1].textContent.includes("Other Client"))) {
                    throw new Error("unexpected database row order: " + rows.map((r) => r.textContent.trim()).join(" | "));
                }
                if (document.querySelectorAll(".o_databases_connect_btn").length !== 2) {
                    throw new Error("Connect action missing on a database row");
                }
                if (document.querySelectorAll(".o_databases_settings_btn").length !== 2) {
                    throw new Error("Settings action missing on a database row");
                }
                // 1. Opening in a new window keeps the target: window.open carries the form URL and the list stays open.
                const opened = [];
                window.open = (url) => { opened.push(url); return { closed: false }; };
                const firstButton = rows[0].querySelector(".o_databases_settings_btn");
                firstButton.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, button: 0, ctrlKey: true }));
                await waitFor(() => opened.length === 1, "new-window target");
                if (!opened[0].includes("project.project/__FIDU_ID__")) {
                    throw new Error("new-window target does not open the database form: " + opened[0]);
                }
                if (!document.querySelector(".o_databases_project_list .o_data_row")) {
                    throw new Error("control-click should keep the list open in the current window");
                }
                // 2. A normal click prevents default anchor navigation and opens the form with the list pager.
                const plainEvent = new MouseEvent("click", { bubbles: true, cancelable: true, button: 0 });
                firstButton.dispatchEvent(plainEvent);
                if (!plainEvent.defaultPrevented) {
                    throw new Error("Settings click did not prevent default navigation");
                }
                await waitFor(() => formName().includes("Fidu Client"), "Fidu Client form");
                const pager = await waitFor(() => document.querySelector(".o_control_panel .o_pager"), "form pager");
                if (pager.querySelector(".o_pager_value").textContent.trim() !== "1") {
                    throw new Error("expected pager position 1");
                }
                if (pager.querySelector(".o_pager_limit").textContent.trim() !== "2") {
                    throw new Error("expected pager total 2");
                }
                if (!pager.querySelector(".o_pager_previous")) {
                    throw new Error("previous pager button missing at 1/2");
                }
                if (pager.querySelector(".o_pager_next").disabled) {
                    throw new Error("next pager button should be enabled at 1/2");
                }
                pager.querySelector(".o_pager_next").click();
                await waitFor(() => formName().includes("Other Client"), "Other Client form");
                await waitFor(() => document.querySelector(".o_control_panel .o_pager_value")?.textContent.trim() === "2", "pager at 2/2");
                document.querySelector(".o_control_panel .o_pager_previous").click();
                await waitFor(() => formName().includes("Fidu Client"), "Fidu Client form after previous");
                await waitFor(() => document.querySelector(".o_control_panel .o_pager_value")?.textContent.trim() === "1", "pager back at 1/2");
                console.log("test successful");
            })().catch((err) => { console.error(err); throw err; });
            """.replace("__FIDU_ID__", str(fidu_id)).replace("__WAIT__", WAIT_JS),
            login="admin",
            timeout=120,
        )

    def test_a8_settings_hidden_for_users_outside_manager_group(self):
        self.browser_js(
            self._list_url(),
            """
            (async () => {
                __WAIT__
                await waitFor(() => document.querySelector(".o_databases_project_list .o_data_row"), "assigned database row");
                const rows = [...document.querySelectorAll(".o_databases_project_list .o_data_row")];
                if (rows.length !== 1 || !rows[0].textContent.includes("Fidu Client")) {
                    throw new Error("database user should only see the assigned database");
                }
                if (document.querySelector(".o_databases_settings_btn")) {
                    throw new Error("Settings action must be hidden outside the databases manager group");
                }
                if (!document.querySelector(".o_databases_connect_btn")) {
                    throw new Error("Connect action should stay available to database users");
                }
                console.log("test successful");
            })().catch((err) => { console.error(err); throw err; });
            """.replace("__WAIT__", WAIT_JS),
            login="a8.db.user",
            timeout=90,
        )
