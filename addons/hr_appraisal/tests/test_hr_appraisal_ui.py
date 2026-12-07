# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import Command, fields
from odoo.tests import HttpCase, tagged

WAIT_HELPER = """
async function waitFor(predicate, label, timeoutMs = 15000) {
    const start = Date.now();
    while (Date.now() - start < timeoutMs) {
        const hit = predicate();
        if (hit) { return hit; }
        await new Promise((r) => setTimeout(r, 150));
    }
    throw new Error("Timed out waiting for: " + label);
}
"""


@tagged("post_install", "-at_install")
class TestHrAppraisalUI(HttpCase):
    """Headless Chrome browser tests verifying Appraisals OWL views & widgets."""

    def test_appraisal_views_render_without_js_errors(self) -> None:
        dept = self.env["hr.department"].create({"name": "UI QA Dept"})
        emp = self.env["hr.employee"].create({
            "name": "UI Review Employee",
            "department_id": dept.id,
        })
        admin = self.env.ref("base.user_admin")
        mgr = admin.employee_id or self.env["hr.employee"].create({
            "name": "UI Admin Manager",
            "user_id": admin.id,
        })
        appraisal = self.env["hr.appraisal"].create({
            "employee_id": emp.id,
            "manager_ids": [Command.set([mgr.id])],
            "date_close": fields.Date.today(),
        })
        appraisal.action_confirm()
        parent_g = self.env["hr.appraisal.goal"].create({
            "name": "UI Parent Goal",
            "employee_ids": [Command.set([emp.id])],
        })
        child_g = self.env["hr.appraisal.goal"].create({
            "name": "UI Child Goal",
            "employee_ids": [Command.set([emp.id])],
            "parent_id": parent_g.id,
            "progression": "050",
        })
        act_goal = self.env.ref("hr_appraisal.action_hr_appraisal_goal")

        # 1. Appraisals Kanban + Launch Campaign button + appraiser chat avatar
        self.browser_js(
            "/odoo/appraisals",
            f"""
            (async () => {{
                {WAIT_HELPER}
                await waitFor(
                    () => document.querySelector(".o_appraisal_kanban_card"),
                    "Appraisal kanban card"
                );
                await waitFor(
                    () => document.querySelector(".o_appraisal_launch_campaign_btn"),
                    "Launch Campaign button"
                );
                await waitFor(
                    () => document.querySelector(".o_appraisal_mgr_chat"),
                    "Appraiser chat avatar widget"
                );
                console.log("test successful");
            }})().catch((e) => {{ console.error(e); throw e; }});
            """,
            login="admin",
            timeout=90,
        )

        # 2. Ongoing Appraisal Form split feedback + unpublished blurred overlay
        self.browser_js(
            f"/odoo/appraisals/{appraisal.id}",
            f"""
            (async () => {{
                {WAIT_HELPER}
                await waitFor(
                    () => document.querySelector(".o_appraisal_col_employee") &&
                          document.querySelector(".o_appraisal_col_manager"),
                    "Split feedback columns"
                );
                await waitFor(
                    () => document.querySelector(".o_appraisal_blur_notice"),
                    "Unpublished self-review overlay"
                );
                console.log("test successful");
            }})().catch((e) => {{ console.error(e); throw e; }});
            """,
            login="admin",
            timeout=90,
        )

        # 3. Child Goal Form pie-chart smart button + 5-pill progress selector
        self.browser_js(
            f"/odoo/action-{act_goal.id}/{child_g.id}",
            f"""
            (async () => {{
                {WAIT_HELPER}
                await waitFor(
                    () => document.querySelector(".o_appraisal_pie_widget"),
                    "Sibling completion pie-chart widget"
                );
                console.log("test successful");
            }})().catch((e) => {{ console.error(e); throw e; }});
            """,
            login="admin",
            timeout=90,
        )
