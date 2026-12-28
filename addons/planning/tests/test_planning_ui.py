# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, datetime, timedelta

from odoo.tests import HttpCase, tagged

WAIT_HELPER_JS = """
const waitFor = (fn, label, ms = 20000) =>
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
const assertNoFaIcons = () => {
    const fa = document.querySelectorAll("i.fa, span.fa");
    if (fa.length > 0) {
        throw new Error("Found forbidden FontAwesome icon(s): " + fa[0].outerHTML);
    }
};
"""


@tagged("post_install", "-at_install")
class TestPlanningUI(HttpCase):
    """Headless Chrome end-to-end UI tests for Planning (Scenarios A1-A8)."""

    def _seed_ui_fixtures(self):
        today = date.today()
        # Monday inside the admin user's locale week (matches web_gantt timeline_dates.js
        # localization.weekStart so Sunday in en_US opens the Sun..Sat week starting today).
        admin = self.env.ref("base.user_admin")
        lang = self.env["res.lang"].search([("code", "=", admin.lang or "en_US")], limit=1)
        week_start = int(lang.week_start or 1)
        locale_week_start = today - timedelta(days=(today.isoweekday() + 7 - week_start) % 7)
        week_mon = locale_week_start + timedelta(days=(1 - locale_week_start.isoweekday()) % 7)
        tue = week_mon + timedelta(days=1)
        wed = week_mon + timedelta(days=2)
        thu = week_mon + timedelta(days=3)

        role_dev = self.env["planning.role"].create(
            {"name": "Developer", "color": 2, "sequence": 1}
        )
        role_cm = self.env["planning.role"].create(
            {"name": "Community Manager", "color": 3, "sequence": 2}
        )
        role_crane = self.env["planning.role"].create(
            {"name": "Crane", "color": 8, "sequence": 3}
        )

        # Ensure employee for Marc Demo / UI employee user
        group_user = self.env.ref("base.group_user")
        group_plan_user = self.env.ref("planning.group_planning_user")
        emp_user = self.env["res.users"].create(
            {
                "name": "UI Employee",
                "login": "planning_ui_emp",
                "password": "planning_ui_emp",
                "email": "planning.ui.emp@example.com",
                "group_ids": [(6, 0, [group_user.id, group_plan_user.id])],
            }
        )
        emp = self.env["hr.employee"].create(
            {
                "name": "UI Employee",
                "user_id": emp_user.id,
                "work_email": "planning.ui.emp@example.com",
                "job_title": "Experienced Developer",
                "planning_role_ids": [(6, 0, [role_dev.id, role_cm.id])],
                "default_planning_role_id": role_dev.id,
            }
        )
        mat = self.env["resource.resource"].create(
            {
                "name": "Crane 1",
                "resource_type": "material",
                "color": 4,
                "role_ids": [(6, 0, [role_crane.id])],
                "default_role_id": role_crane.id,
                "calendar_id": self.env.company.resource_calendar_id.id,
            }
        )

        # Seed current-week shifts: open, assigned, conflicting, draft, unscheduled
        # Plus one shift in the previous week to verify Copy Previous Week (F2)
        prev_tue = tue - timedelta(days=7)
        self.env["planning.slot"].create(
            [
                {
                    "resource_ids": [(6, 0, [emp.resource_id.id])],
                    "role_id": role_dev.id,
                    "start_datetime": datetime(prev_tue.year, prev_tue.month, prev_tue.day, 8, 0),
                    "end_datetime": datetime(prev_tue.year, prev_tue.month, prev_tue.day, 12, 0),
                    "state": "2_published",
                    "name": "Prev week shift",
                },
                {
                    "role_id": role_cm.id,
                    "start_datetime": datetime(week_mon.year, week_mon.month, week_mon.day, 7, 0),
                    "end_datetime": datetime(week_mon.year, week_mon.month, week_mon.day, 11, 0),
                    "state": "2_published",
                    "name": "Open shift note",
                },
                {
                    "resource_ids": [(6, 0, [emp.resource_id.id])],
                    "role_id": role_dev.id,
                    "start_datetime": datetime(tue.year, tue.month, tue.day, 8, 0),
                    "end_datetime": datetime(tue.year, tue.month, tue.day, 12, 0),
                    "state": "2_published",
                    "name": "Sprint shift",
                },
                {
                    "resource_ids": [(6, 0, [mat.id])],
                    "role_id": role_crane.id,
                    "start_datetime": datetime(wed.year, wed.month, wed.day, 12, 0),
                    "end_datetime": datetime(wed.year, wed.month, wed.day, 16, 0),
                    "state": "2_published",
                },
                {
                    "resource_ids": [(6, 0, [mat.id])],
                    "role_id": role_crane.id,
                    "start_datetime": datetime(wed.year, wed.month, wed.day, 12, 0),
                    "end_datetime": datetime(wed.year, wed.month, wed.day, 16, 0),
                    "state": "2_published",
                },
                {
                    "resource_ids": [(6, 0, [emp.resource_id.id])],
                    "role_id": role_dev.id,
                    "start_datetime": datetime(thu.year, thu.month, thu.day, 8, 0),
                    "end_datetime": datetime(thu.year, thu.month, thu.day, 12, 0),
                    "state": "1_draft",
                },
                {
                    "role_id": role_dev.id,
                    "allocated_hours": 4.0,
                    "name": "Unscheduled backlog item",
                },
            ]
        )
        return emp_user, week_mon

    def test_01_manager_gantt_popover_actions_sidepanel_and_publish(self):
        self._seed_ui_fixtures()
        code = (
            WAIT_HELPER_JS
            + """
(async () => {
    await waitFor(
        () => document.querySelector(".o_planning_gantt_view"),
        "planning gantt"
    );
    await waitFor(() => document.querySelector(".o_tl_pill"), "at least one pill");
    assertNoFaIcons();

    // Verify top manager buttons: New, Publish, Actions
    const btnsText = [...document.querySelectorAll(".o_planning_gantt_buttons button")]
        .map((b) => b.textContent.trim());
    if (!btnsText.some((t) => t.includes("New"))) throw new Error("Missing New button");
    if (!btnsText.some((t) => t.includes("Publish"))) throw new Error("Missing Publish button");
    if (!btnsText.some((t) => t.includes("Actions"))) throw new Error("Missing Actions button");

    // F1: Single-week viewport (7 columns, not 21) and side panel starts collapsed
    const weekCols = document.querySelectorAll(".o_tl_col");
    if (weekCols.length !== 7) {
        throw new Error("Expected 7 columns in single-week Gantt, got: " + weekCols.length);
    }
    if (document.querySelector(".o_tl_panel")) {
        throw new Error("Side panel should start collapsed on fresh load");
    }

    // F1: Single-line inline row header truncation (no vertical wrap/clip)
    const subEl = document.querySelector(".o_planning_row_sub");
    if (subEl) {
        const labelRect = subEl.closest(".o_tl_row_label").getBoundingClientRect();
        if (labelRect.height > 34) {
            throw new Error("Row header label wrapped onto multiple lines: " + labelRect.height);
        }
    }

    // Verify row headers: Open Shifts, employee avatar + job title, material wrench
    const headersText = [...document.querySelectorAll(".o_tl_row_header")]
        .map((h) => h.textContent.trim());
    if (!headersText.some((t) => t.includes("Open Shifts"))) {
        throw new Error("Missing Open Shifts row header");
    }
    if (!document.querySelector(".o_planning_row_avatar")) {
        throw new Error("Missing employee avatar in Gantt row header");
    }
    if (!document.querySelector(".o_planning_row_wrench")) {
        throw new Error("Missing material wrench icon in Gantt row header");
    }

    // Open Actions dropdown -> verify Copy previous week, Auto Plan, Print
    document.querySelector(".o_planning_btn_actions").click();
    await waitFor(() => document.querySelector(".o_planning_actions_menu"), "Actions menu");
    const menuText = document.querySelector(".o_planning_actions_menu").textContent;
    const hasActions =
        menuText.includes("Copy previous week") &&
        menuText.includes("Auto Plan") &&
        menuText.includes("Print");
    if (!hasActions) {
        throw new Error("Actions dropdown missing items: " + menuText);
    }
    // F2: Copy previous week must copy prior week's shift and show Undo toast
    document.querySelector(".o_planning_action_copy_prev").click();
    const copyToast = await waitFor(
        () => document.querySelector(".o_notification"),
        "Copy toast"
    );
    if (!copyToast.textContent.includes("Undo")) {
        throw new Error("Copy previous week failed: " + copyToast.textContent);
    }
    const undoCopyBtn = [...copyToast.querySelectorAll("button")].find((b) =>
        b.textContent.includes("Undo")
    );
    if (undoCopyBtn) undoCopyBtn.click();
    // Wait for the Undo reload/re-render to settle before clicking a pill; a
    // click on the replaced DOM node would be lost under slow CI rendering.
    await new Promise((r) => setTimeout(r, 800));

    // F3: Click conflicting Crane pill -> verify Shift Popover single-line header + footer
    let pop = null;
    for (let attempt = 0; attempt < 6 && !pop; attempt++) {
        const cranePill = [...document.querySelectorAll(".o_tl_pill")].find((p) =>
            p.textContent.includes("Crane")
        ) || document.querySelector(".o_tl_pill");
        if (cranePill) cranePill.click();
        try {
            pop = await waitFor(
                () => document.querySelector(".o_planning_popover_footer"),
                "shift popover",
                3000
            );
        } catch (err) {
            await new Promise((r) => setTimeout(r, 400));
        }
    }
    if (!pop) throw new Error("Timeout waiting for shift popover");
    if (!pop.textContent.includes("Edit") || !pop.textContent.includes("Unschedule")) {
        throw new Error("Shift popover missing Edit/Unschedule: " + pop.textContent);
    }
    if (!pop.querySelector(".o_planning_popover_delete")) {
        throw new Error("Shift popover missing delete icon button");
    }
    const conflictBadge = document.querySelector(".o_planning_conflict_badge");
    const rangeSpan = document.querySelector(
        ".o_planning_popover_card .o_planning_daterange_hours"
    );
    if (conflictBadge && rangeSpan) {
        const bRect = conflictBadge.getBoundingClientRect();
        const rRect = rangeSpan.getBoundingClientRect();
        if (Math.abs(bRect.top - rRect.top) > 12) {
            throw new Error(
                "Popover conflict badge wrapped onto another line: " +
                    JSON.stringify({ badgeTop: bRect.top, rangeTop: rRect.top })
            );
        }
    }

    // Open Publish modal via toolbar Publish button
    document.querySelector(".o_planning_btn_publish").click();
    const modal = await waitFor(() => document.querySelector(".modal-content"), "Publish wizard");
    if (!modal.textContent.includes("Publish")) {
        throw new Error("Publish wizard modal did not render properly");
    }
    console.log("test successful");
})().catch((err) => {
    console.error(err);
});
"""
        )
        self.browser_js("/odoo/planning", code, login="admin")

    def test_02_schedule_by_role_calendar_list_analysis_and_config(self):
        self._seed_ui_fixtures()
        # 1. Schedule by Role Gantt
        code_role = (
            WAIT_HELPER_JS
            + """
(async () => {
    await waitFor(() => document.querySelector(".o_planning_gantt_view"), "role gantt");
    await waitFor(() => document.querySelector(".o_tl_group_row"), "role group rows");
    assertNoFaIcons();
    const groupTexts = [...document.querySelectorAll(".o_tl_group_row .o_tl_row_header")]
        .map((e) => e.textContent.trim());
    if (!groupTexts.some((t) => t.includes("Developer"))) {
        throw new Error("Missing Developer role group row: " + JSON.stringify(groupTexts));
    }
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        )
        self.browser_js("/odoo/planning-by-role", code_role, login="admin")

        # 2. Planning Analysis Pivot & Graph
        code_analysis = (
            WAIT_HELPER_JS
            + """
(async () => {
    await waitFor(() => document.querySelector(".o_pivot table"), "planning analysis pivot");
    assertNoFaIcons();
    const graphBtn = document.querySelector("button.o_switch_view.o_graph");
    if (!graphBtn) throw new Error("Missing Graph switch button");
    graphBtn.click();
    await waitFor(
        () => document.querySelector(".o_graph_canvas_container canvas"),
        "planning analysis graph"
    );
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        )
        self.browser_js("/odoo/planning-analysis", code_analysis, login="admin")

        # 3. Config screens: Roles, Shift Templates, Materials
        for path, expected in (
            ("/odoo/planning-roles", "Developer"),
            ("/odoo/shift-templates", "9:00 - 17:00"),
            ("/odoo/planning-materials", "Crane 1"),
        ):
            code_cfg = (
                WAIT_HELPER_JS
                + f"""
(async () => {{
    await waitFor(() => document.querySelector(".o_list_renderer"), "list view for {path}");
    assertNoFaIcons();
    const body = document.querySelector(".o_list_renderer").textContent;
    if (!body.includes("{expected}")) {{
        throw new Error("Expected {expected} on {path}, got: " + body.slice(0, 200));
    }}
    console.log("test successful");
}})().catch((err) => console.error(err));
"""
            )
            self.browser_js(path, code_cfg, login="admin")

    def test_03_employee_my_planning_and_email_linked_gantt(self):
        emp_user, week_mon = self._seed_ui_fixtures()
        week_sun = week_mon + timedelta(days=6)
        # 1. My Planning Calendar (non-manager)
        code_cal = (
            WAIT_HELPER_JS
            + """
(async () => {
    await waitFor(() => document.querySelector(".o_calendar_view"), "my planning calendar");
    assertNoFaIcons();
    // Non-manager must NOT see Publish or Auto Plan
    const btnText = [...document.querySelectorAll(".o_planning_calendar_buttons button")]
        .map((b) => b.textContent.trim()).join(" ");
    if (btnText.includes("Publish") || btnText.includes("Auto Plan")) {
        throw new Error("Non-manager must not see manager buttons: " + btnText);
    }
    if (!btnText.includes("Print")) {
        throw new Error("Non-manager must see Print button on Week scale");
    }
    // F6: Open Shifts must be pinned first above UI Employee in Resources sidebar
    const filterItems = await waitFor(() => {
        const items = [...document.querySelectorAll(".o_calendar_filter_item")];
        return items.length >= 2 ? items : null;
    }, "calendar resource filters");
    const filterLabels = filterItems.map((el) => el.textContent.trim());
    if (!filterLabels[0].includes("Open Shifts")) {
        throw new Error("Open Shifts must be pinned first, got: " + JSON.stringify(filterLabels));
    }
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        )
        self.browser_js("/odoo/my-planning", code_cal, login=emp_user.login)

        # 2. Email-linked My Planning Gantt with date_start/date_end query params
        url = (
            f"/odoo/action-planning.planning_action_open_shift"
            f"?date_start={week_mon.isoformat()}&date_end={week_sun.isoformat()}"
        )
        code_gantt = (
            WAIT_HELPER_JS
            + """
(async () => {
    await waitFor(() => document.querySelector(".o_planning_gantt_view"), "employee gantt");
    await waitFor(() => document.querySelector(".o_tl_pill"), "employee visible pills");
    assertNoFaIcons();
    // Range picker must show custom start/stop dates
    const rangeStart = document.querySelector(".o_tl_range_start");
    const rangeStop = document.querySelector(".o_tl_range_stop");
    if (!rangeStart || !rangeStop) {
        throw new Error("Expected custom date_start/date_end range button");
    }
    // Non-manager must NOT see New/Publish/Actions
    if (document.querySelector(".o_planning_btn_publish")) {
        throw new Error("Non-manager saw Publish button");
    }
    // F8: Total row header must render visible "Total" label above the progress bar
    const totalRow = document.querySelector(".o_tl_total_row .o_tl_row_header");
    if (totalRow) {
        const lbl = totalRow.querySelector(".o_tl_row_label");
        const line = totalRow.querySelector(".o_tl_row_line");
        const bar = totalRow.querySelector(".o_tl_progress");
        if (!lbl || lbl.getBoundingClientRect().width < 25) {
            throw new Error("Total row label collapsed: " + lbl?.getBoundingClientRect().width);
        }
        if (
            bar &&
            line &&
            bar.getBoundingClientRect().top < line.getBoundingClientRect().bottom - 2
        ) {
            throw new Error("Total row progress bar overlapped label row");
        }
    }
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        )
        self.browser_js(url, code_gantt, login=emp_user.login)

    def test_04_shift_modal_templates_repeat_calendar_list_and_settings(self):
        self._seed_ui_fixtures()
        # 1. Open Add Shift modal from Gantt -> verify template bar & Repeat toggle
        code_modal = (
            WAIT_HELPER_JS
            + """
(async () => {
    await waitFor(
        () => document.querySelector(".o_planning_gantt_view"),
        "planning gantt"
    );
    document.querySelector(".o_tl_button_add").click();
    const modal = await waitFor(
        () => document.querySelector(".modal-content"),
        "Add Shift modal"
    );
    assertNoFaIcons();
    // F4: Modal title must be "Add Shift" (not "Create") and default duration 8h (not 40h)
    const modalTitle = (modal.querySelector(".modal-title")?.textContent || "").trim();
    if (modalTitle !== "Add Shift") {
        throw new Error("Expected Add Shift modal title, got: " + modalTitle);
    }
    const allocInput = modal.querySelector("div[name='allocated_hours'] input");
    if (allocInput && allocInput.value && allocInput.value.includes("40")) {
        throw new Error("Expected 8h default shift duration, got: " + allocInput.value);
    }
    if (!modal.querySelector(".o_planning_template_bar")) {
        throw new Error("Missing Shift Templates quick-fill bar in modal");
    }
    const repeatBtn = modal.querySelector(
        ".o_planning_repeat_toggle button, .o_planning_repeat_toggle input"
    );
    if (!repeatBtn) {
        throw new Error("Missing Repeat toggle in shift modal");
    }
    // F9: Date range start/end must stay single-line and never overlap Repeat toggle
    const dateBtns = [
        ...modal.querySelectorAll(".o_planning_shift_date_row .o_field_daterange .o_input"),
    ];
    if (dateBtns.length >= 2) {
        const startR = dateBtns[0].getBoundingClientRect();
        const endR = dateBtns[dateBtns.length - 1].getBoundingClientRect();
        const repR = repeatBtn.getBoundingClientRect();
        if (startR.height > 36) {
            throw new Error("Date start wrapped onto multiple lines: " + startR.height);
        }
        if (endR.right > repR.left + 1) {
            throw new Error(
                "Repeat toggle overlapped date end: " +
                    JSON.stringify({ endRight: endR.right, repeatLeft: repR.left })
            );
        }
    }
    repeatBtn.click();
    await waitFor(
        () => modal.textContent.includes("Repeat every"),
        "Repeat every inline controls"
    );
    // Discard modal so no dirty form view stays open at test completion
    const discardBtn = modal.querySelector(
        "button.o_form_button_cancel, footer .btn-secondary, .btn-close"
    );
    if (discardBtn) discardBtn.click();
    await waitFor(() => !document.querySelector(".modal-content"), "modal closed");
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        )
        self.browser_js("/odoo/planning", code_modal, login="admin")

        # 2. Switch to Calendar and List views on /odoo/planning
        code_views = (
            WAIT_HELPER_JS
            + """
(async () => {
    await waitFor(
        () => document.querySelector(".o_planning_gantt_view"),
        "planning gantt"
    );
    document.querySelector("button.o_switch_view.o_calendar").click();
    await waitFor(() => document.querySelector(".o_calendar_view"), "calendar view");
    assertNoFaIcons();
    const calBtns = [...document.querySelectorAll(".o_planning_calendar_buttons button")]
        .map((b) => b.textContent.trim()).join(" ");
    if (!calBtns.includes("Publish") || !calBtns.includes("Auto Plan")) {
        throw new Error("Manager calendar missing buttons: " + calBtns);
    }
    const legend = await waitFor(
        () => document.querySelector(".o_planning_calendar_legend"),
        "Published/Draft legend"
    );
    if (!legend.textContent.includes("Published") || !legend.textContent.includes("Draft")) {
        throw new Error("Calendar legend incomplete: " + legend.textContent);
    }
    document.querySelector("button.o_switch_view.o_list").click();
    await waitFor(() => document.querySelector(".o_list_renderer"), "shifts list view");
    assertNoFaIcons();
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        )
        self.browser_js("/odoo/planning", code_views, login="admin")

        # 3. Settings screen: verify Shift Changes policy & zero out-of-scope toggles
        code_settings = (
            WAIT_HELPER_JS
            + """
(async () => {
    const appTab = await waitFor(
        () => document.querySelector(".settings_tab .tab[data-key='planning']"),
        "Planning settings tab"
    );
    appTab.click();
    const pane = await waitFor(
        () => document.querySelector(".app_settings_block[data-key='planning']"),
        "Planning settings block"
    );
    assertNoFaIcons();
    const text = pane.textContent;
    if (!text.includes("Shift Changes")) {
        throw new Error("Missing Shift Changes setting: " + text.slice(0, 200));
    }
    if (text.includes("Plan your projects") || text.includes("upgrade_boolean")) {
        throw new Error("Found out-of-scope toggle in Planning settings");
    }
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        )
        self.browser_js("/odoo/settings", code_settings, login="admin")

    def test_05_employee_self_service_modal_and_avatar_card_and_auto_plan(self):
        emp_user, week_mon = self._seed_ui_fixtures()

        # 1. Manager clicks UI Employee's avatar -> AvatarCard displays Roles
        code_avatar = (
            WAIT_HELPER_JS
            + """
(async () => {
    const avatar = await waitFor(() => {
        const rows = [...document.querySelectorAll(".o_tl_row_header")];
        const target = rows.find((r) => r.textContent.includes("UI Employee"));
        return target ? target.querySelector(".o_planning_row_avatar") : null;
    }, "UI Employee row avatar");
    avatar.click();
    const card = await waitFor(() => {
        const el = document.querySelector(".o_avatar_card");
        return el && (el.textContent.includes("Roles") || el.textContent.includes("Developer"))
            ? el
            : null;
    }, "Resource AvatarCard popover with planning roles");
    assertNoFaIcons();
    if (!card.textContent.includes("Roles") && !card.textContent.includes("Developer")) {
        throw new Error("AvatarCard missing planning roles: " + card.textContent);
    }
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        )
        self.browser_js("/odoo/planning", code_avatar, login="admin")

        # 2. Manager runs Actions -> Auto Plan -> verifies Undo notification
        code_auto = (
            WAIT_HELPER_JS
            + """
(async () => {
    await waitFor(() => document.querySelector(".o_planning_btn_actions"), "Actions btn");
    document.querySelector(".o_planning_btn_actions").click();
    const apItem = await waitFor(
        () => document.querySelector(".o_planning_action_auto_plan"),
        "Auto Plan menu item"
    );
    apItem.click();
    const toast = await waitFor(
        () => document.querySelector(".o_notification"),
        "Auto Plan notification"
    );
    if (!toast.textContent.includes("Undo") && !toast.textContent.includes("No open shifts")) {
        throw new Error("Unexpected Auto Plan toast: " + toast.textContent);
    }
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        )
        self.browser_js("/odoo/planning", code_auto, login="admin")

        # 3. Employee opens future assigned shift -> sees Request Replacement button
        next_mon = week_mon + timedelta(days=7)
        next_sun = next_mon + timedelta(days=6)
        emp_rec = self.env["hr.employee"].search([("user_id", "=", emp_user.id)], limit=1)
        role_dev = self.env["planning.role"].search([("name", "=", "Developer")], limit=1)
        self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [emp_rec.resource_id.id])],
                "role_id": role_dev.id,
                "start_datetime": datetime(next_mon.year, next_mon.month, next_mon.day, 8, 0),
                "end_datetime": datetime(next_mon.year, next_mon.month, next_mon.day, 12, 0),
                "state": "2_published",
                "name": "Future sprint shift",
            }
        )
        url = (
            f"/odoo/action-planning.planning_action_open_shift"
            f"?date_start={next_mon.isoformat()}&date_end={next_sun.isoformat()}"
        )
        code_emp_modal = (
            WAIT_HELPER_JS
            + """
(async () => {
    await waitFor(() => document.querySelector(".o_planning_gantt_view"), "emp gantt");
    const pills = await waitFor(() => {
        const list = [...document.querySelectorAll(".o_tl_pill")];
        return list.length ? list : null;
    }, "emp pills");
    pills[0].click();
    const viewBtn = await waitFor(
        () => document.querySelector(".o_tl_popover_button"),
        "popover View button"
    );
    if (!viewBtn.textContent.includes("Edit") && !viewBtn.textContent.includes("View")) {
        throw new Error("Popover button should offer View or Edit, got: " + viewBtn.textContent);
    }
    viewBtn.click();
    const modal = await waitFor(
        () => document.querySelector(".modal-content"),
        "employee shift modal"
    );
    assertNoFaIcons();
    // F4: Employee shift modal must display shift name, NOT generic "Open"
    const empTitle = (modal.querySelector(".modal-title")?.textContent || "").trim();
    if (empTitle === "Open" || !empTitle.includes("Developer")) {
        throw new Error("Expected shift display name in modal title, got: " + empTitle);
    }
    const footerTxt = modal.textContent;
    if (
        !footerTxt.includes("Take Shift") &&
        !footerTxt.includes("Request Replacement") &&
        !footerTxt.includes("Remove Myself")
    ) {
        throw new Error("Missing employee self-service buttons in modal: " + footerTxt);
    }
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        )
        self.browser_js(url, code_emp_modal, login=emp_user.login)

    def test_06_gantt_recurring_shift_delete_prompts_scope(self):
        """F7 regression: deleting a recurring shift from Gantt opens Delete Recurrent Shift."""
        _, week_mon = self._seed_ui_fixtures()
        role_dev = self.env["planning.role"].search([("name", "=", "Developer")], limit=1)
        emp = self.env["hr.employee"].search([("name", "=", "UI Employee")], limit=1)
        fri = week_mon + timedelta(days=4)
        self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [emp.resource_id.id])],
                "role_id": role_dev.id,
                "start_datetime": datetime(fri.year, fri.month, fri.day, 9, 0),
                "end_datetime": datetime(fri.year, fri.month, fri.day, 13, 0),
                "name": "Recurring Standup",
                "repeat": True,
                "repeat_interval": 1,
                "repeat_unit": "week",
                "repeat_type": "x_times",
                "repeat_number": 3,
            }
        )
        code = (
            WAIT_HELPER_JS
            + """
(async () => {
    await waitFor(() => document.querySelector(".o_planning_gantt_view"), "gantt");
    const recPill = await waitFor(() => {
        return [...document.querySelectorAll(".o_tl_pill")].find((p) =>
            p.textContent.includes("9:00 AM")
        );
    }, "recurring shift pill");
    recPill.click();
    const delBtn = await waitFor(
        () => document.querySelector(".o_planning_popover_delete"),
        "popover delete icon"
    );
    delBtn.click();
    const dlg = await waitFor(
        () => document.querySelector(".modal-content"),
        "Delete Recurrent Shift dialog"
    );
    const txt = dlg.textContent;
    if (
        !txt.includes("Delete Recurrent Shift") ||
        !txt.includes("This and following shifts") ||
        !txt.includes("All shifts")
    ) {
        throw new Error("Expected Delete Recurrent Shift scope dialog, got: " + txt);
    }
    // Select All shifts and confirm deletion
    const allRadio = dlg.querySelector("#planning_scope_all");
    if (allRadio) allRadio.click();
    const confirmBtn = dlg.querySelector(".modal-footer .btn-danger");
    confirmBtn.click();
    await waitFor(() => !document.querySelector(".modal-content"), "scope dialog closed");
    await waitFor(
        () => ![...document.querySelectorAll(".o_tl_pill")].some(
            (p) => p.textContent.includes("9:00 AM")
        ),
        "recurring pill removed from Gantt after action_unlink"
    );
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        )
        self.browser_js("/odoo/planning", code, login="admin")
        remaining = self.env["planning.slot"].search([("name", "=", "Recurring Standup")])
        self.assertEqual(len(remaining), 0)

    def test_07_url_date_scoping_gated_to_planning(self):
        """R11: date_start/date_end in the URL must not scope non-planning lists."""
        code = (
            WAIT_HELPER_JS
            + """
(async () => {
    await waitFor(() => document.querySelector(".o_list_view"), "partner list");
    await waitFor(
        () => document.querySelector(".o_data_row") || document.querySelector(".o_view_nocontent"),
        "partner rows"
    );
    if (document.querySelector(".o_error_dialog")) {
        throw new Error("Non-planning list opened an error dialog");
    }
    const text = document.body.textContent || "";
    if (text.includes("Invalid field") || text.includes("Oops")) {
        throw new Error(
            "Non-planning list applied the planning date domain: " + text.slice(0, 300)
        );
    }
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        )
        self.browser_js(
            "/odoo/action-base.action_partner_form?date_start=2026-01-01&date_end=2026-01-31",
            code,
            login="admin",
            timeout=120,
        )
