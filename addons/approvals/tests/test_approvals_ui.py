# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import Command
from odoo.tests.common import HttpCase, tagged

from .test_approvals import MINIMAL_PDF_BYTES

WAIT_JS = """
const waitFor = (predicate, label, timeoutMs = 18000) =>
    new Promise((resolve, reject) => {
        const started = Date.now();
        const poll = () => {
            const val = predicate();
            if (val) return resolve(val);
            if (Date.now() - started > timeoutMs) {
                return reject(new Error("Timed out waiting for: " + label));
            }
            setTimeout(poll, 120);
        };
        poll();
    });
"""


@tagged("post_install", "-at_install")
class TestApprovalsUI(HttpCase):
    """Headless Chrome checks verifying Approvals views and inline activity actions."""

    def _seed_request_fixture(self) -> tuple[object, object]:
        admin = self.env.ref("base.user_admin")
        requester = self.env["res.users"].create(
            {
                "name": "UI Requester",
                "login": "ui.requester@approvals.test",
                "email": "ui.requester@approvals.test",
                "company_id": self.env.company.id,
                "company_ids": [Command.set([self.env.company.id])],
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        partner = self.env["res.partner"].create({"name": "Harbor Systems"})
        category = self.env.ref("approvals.approval_category_data_payment")
        req = self.env["approval.request"].create(
            {
                "name": "UI Smoke Pending Approval",
                "category_id": category.id,
                "request_owner_id": requester.id,
                "partner_id": partner.id,
                "amount": 2750.0,
                "reference": "UI-2026-01",
                "approver_ids": [Command.create({"user_id": admin.id, "required": True})],
            }
        )
        att = self.env["ir.attachment"].create(
            {
                "name": "ui_brief.pdf",
                "raw": MINIMAL_PDF_BYTES,
                "mimetype": "application/pdf",
                "res_model": "approval.request",
                "res_id": req.id,
            }
        )
        req.message_main_attachment_id = att
        req.action_confirm()
        return category, req

    def test_approvals_views_and_chatter_inline_actions(self) -> None:
        category, req = self._seed_request_fixture()
        act_dashboard = self.env.ref("approvals.approval_category_action")
        act_my = self.env.ref("approvals.approval_request_action")
        act_review = self.env.ref("approvals.approval_request_action_to_review")
        act_all = self.env.ref("approvals.approval_request_action_all")
        act_config = self.env.ref("approvals.approval_category_action_config")

        # 1. Dashboard Kanban (top-left New Request + category cards + To Review counter)
        self.browser_js(
            f"/odoo/action-{act_dashboard.id}",
            f"""
            (async () => {{
                {WAIT_JS}
                await waitFor(
                    () => document.querySelector(".o_approvals_dashboard_new_btn"),
                    "Dashboard top-left New Request CTA"
                );
                const cards = await waitFor(() => {{
                    const list = document.querySelectorAll(".o_approvals_cat_card");
                    return list.length >= 8 ? list : null;
                }}, "8 category cards on Dashboard");
                if (!cards[0].querySelector(".o_approvals_new_req_btn")) {{
                    throw new Error("Category card missing New Request button");
                }}
                if (!document.querySelector(".o_approvals_review_btn")) {{
                    throw new Error("Dashboard missing To Review counter pill");
                }}
                console.log("test successful");
            }})().catch((err) => {{ console.error(err); throw err; }});
            """,
            login="admin",
            timeout=90,
        )

        # 2. My Requests Kanban (5 lifecycle stage columns)
        self.browser_js(
            f"/odoo/action-{act_my.id}",
            f"""
            (async () => {{
                {WAIT_JS}
                await waitFor(
                    () => document.querySelector(".o_approvals_request_kanban"),
                    "My Requests Kanban board"
                );
                const cols = await waitFor(() => {{
                    const groups = document.querySelectorAll(".o_kanban_group");
                    return groups.length >= 5 ? groups : null;
                }}, "Five status columns");
                if (cols.length < 5) {{
                    throw new Error("Expected 5 status columns, got " + cols.length);
                }}
                if (document.querySelector(".o-kanban-button-new")) {{
                    throw new Error("My Requests Kanban should omit top-left New button");
                }}
                if (document.querySelector(".o_kanban_quick_add")) {{
                    throw new Error("My Requests Kanban should omit column quick-create");
                }}
                console.log("test successful");
            }})().catch((err) => {{ console.error(err); throw err; }});
            """,
            login="admin",
            timeout=90,
        )

        # 3. Approvals to Review list
        self.browser_js(
            f"/odoo/action-{act_review.id}",
            f"""
            (async () => {{
                {WAIT_JS}
                await waitFor(
                    () => document.body.textContent.includes("UI Smoke Pending Approval"),
                    "Pending request row in Approvals to Review"
                );
                console.log("test successful");
            }})().catch((err) => {{ console.error(err); throw err; }});
            """,
            login="admin",
            timeout=90,
        )

        # 4. All Approvals List -> Kanban quick Approve/Refuse buttons
        self.browser_js(
            f"/odoo/action-{act_all.id}",
            f"""
            (async () => {{
                {WAIT_JS}
                const kanbanSwitch = await waitFor(
                    () => document.querySelector(".o_cp_switch_buttons button.o_kanban"),
                    "Kanban view switch button"
                );
                kanbanSwitch.click();
                await waitFor(
                    () => document.querySelector(".o_approvals_card_approve"),
                    "Inline Approve button on pending Kanban card"
                );
                if (!document.querySelector(".o_approvals_card_refuse")) {{
                    throw new Error("Missing inline Refuse button on pending Kanban card");
                }}
                console.log("test successful");
            }})().catch((err) => {{ console.error(err); throw err; }});
            """,
            login="admin",
            timeout=90,
        )

        # 5. Request Form (pending): header CTAs, preview, smart button, inline Approve
        self.browser_js(
            f"/odoo/action-{act_all.id}/{req.id}",
            f"""
            (async () => {{
                {WAIT_JS}
                await waitFor(
                    () => document.querySelector(".o_approvals_approve_btn"),
                    "Header Approve button"
                );
                await waitFor(
                    () => document.querySelector(".o_approvals_attach_btn"),
                    "Header Attach Document button"
                );
                await waitFor(
                    () => document.querySelector(".o_approvals_docs_stat"),
                    "Documents smart button"
                );
                const inlineApprove = await waitFor(
                    () => document.querySelector(".o_approvals_act_approve"),
                    "Inline Chatter Approve button"
                );
                const inlineRefuse = document.querySelector(".o_approvals_act_refuse");
                if (!inlineRefuse) {{
                    throw new Error("Missing inline Chatter Refuse button");
                }}
                const doneBtn = document.querySelector(
                    ".o-mail-Activity .o-mail-Activity-markDone"
                );
                if (doneBtn && window.getComputedStyle(doneBtn).display !== "none") {{
                    throw new Error("Mark Done button should be hidden on Approval activity");
                }}
                inlineApprove.click();
                await waitFor(
                    () => document.querySelector(".o_approvals_withdraw_btn"),
                    "Withdraw button after inline approval"
                );
                console.log("test successful");
            }})().catch((err) => {{ console.error(err); throw err; }});
            """,
            login="admin",
            timeout=90,
        )
        req.invalidate_recordset()
        self.assertEqual(req.request_status, "approved")

        # 6. Category Configuration Form
        self.browser_js(
            f"/odoo/action-{act_config.id}/{category.id}",
            f"""
            (async () => {{
                {WAIT_JS}
                await waitFor(
                    () => document.querySelector(
                        ".o_approvals_category_form .o_approvals_radio_matrix"
                    ),
                    "Approval Category horizontal radio matrix"
                );
                console.log("test successful");
            }})().catch((err) => {{ console.error(err); throw err; }});
            """,
            login="admin",
            timeout=90,
        )
