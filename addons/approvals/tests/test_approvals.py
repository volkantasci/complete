# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import base64
from datetime import datetime, timedelta

from odoo import Command, fields
from odoo.addons.mail.tools.discuss import Store
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged
from odoo.tools import mute_logger
from psycopg2 import IntegrityError

MINIMAL_PDF_BYTES: bytes = (
    b"%PDF-1.4\n"
    b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
    b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 300] >>\nendobj\n"
    b"xref\n0 4\n"
    b"0000000000 65535 f \n"
    b"0000000009 00000 n \n"
    b"0000000058 00000 n \n"
    b"0000000115 00000 n \n"
    b"trailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n190\n%%EOF\n"
)


@tagged("post_install", "-at_install")
class TestApprovalsWorkflow(TransactionCase):
    """Backend tests covering Scenarios A9-A12, constraints, access rules, and PDF report."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.company = cls.env.company
        cls.other_company = cls.env["res.company"].create({"name": "Sister Holdings"})
        cls.group_internal = cls.env.ref("base.group_user")
        cls.group_officer = cls.env.ref("approvals.group_approval_user")
        cls.group_manager = cls.env.ref("approvals.group_approval_manager")

        cls.user_requester = cls._make_user("req.alice", "Alice Requester", [cls.group_internal])
        cls.user_mgr = cls._make_user("mgr.bruno", "Bruno Manager", [cls.group_internal])
        cls.user_opt_a = cls._make_user("opt.claire", "Claire Approver", [cls.group_officer])
        cls.user_opt_b = cls._make_user("opt.david", "David Approver", [cls.group_internal])
        cls.user_admin_app = cls._make_user("adm.elena", "Elena Admin", [cls.group_manager])
        cls.user_solo = cls._make_user("solo.frank", "Frank NoManager", [cls.group_internal])
        cls.user_orphan = cls._make_user("orp.grace", "Grace MgrNoUser", [cls.group_internal])

        cls.emp_mgr = cls.env["hr.employee"].create(
            {"name": "Bruno Manager", "user_id": cls.user_mgr.id, "company_id": cls.company.id}
        )
        cls.emp_req = cls.env["hr.employee"].create(
            {
                "name": "Alice Requester",
                "user_id": cls.user_requester.id,
                "parent_id": cls.emp_mgr.id,
                "company_id": cls.company.id,
            }
        )
        cls.emp_solo = cls.env["hr.employee"].create(
            {"name": "Frank NoManager", "user_id": cls.user_solo.id, "company_id": cls.company.id}
        )
        cls.emp_unlinked_mgr = cls.env["hr.employee"].create(
            {"name": "Unlinked Director", "company_id": cls.company.id}
        )
        cls.emp_orphan = cls.env["hr.employee"].create(
            {
                "name": "Grace MgrNoUser",
                "user_id": cls.user_orphan.id,
                "parent_id": cls.emp_unlinked_mgr.id,
                "company_id": cls.company.id,
            }
        )
        cls.partner = cls.env["res.partner"].create({"name": "Alpine Supply Co"})
        cls.product_a = cls.env["product.product"].create(
            {
                "name": "Docking Hub",
                "description_purchase": "USB-C Docking Hub Pro",
                "purchase_ok": True,
            }
        )
        cls.product_b = cls.env["product.product"].create(
            {"name": "Monitor Arm", "purchase_ok": True}
        )
        cls.pdf_b64 = base64.b64encode(MINIMAL_PDF_BYTES).decode("ascii")

    @classmethod
    def _make_user(cls, login: str, name: str, groups: list) -> object:
        return cls.env["res.users"].create(
            {
                "name": name,
                "login": f"{login}@approvals.test",
                "email": f"{login}@approvals.test",
                "company_id": cls.company.id,
                "company_ids": [Command.set([cls.company.id])],
                "group_ids": [Command.set([g.id for g in groups])],
            }
        )

    def _attach_pdf(self, request: object, filename: str = "evidence.pdf") -> object:
        return self.env["ir.attachment"].create(
            {
                "name": filename,
                "raw": MINIMAL_PDF_BYTES,
                "mimetype": "application/pdf",
                "res_model": "approval.request",
                "res_id": request.id,
            }
        )

    def _make_contract_category(self) -> object:
        return self.env["approval.category"].create(
            {
                "name": "Test Contract Sign-Off",
                "automated_sequence": True,
                "sequence_code": "TCT-",
                "has_partner": "required",
                "has_reference": "required",
                "has_amount": "optional",
                "requirer_document": "required",
                "manager_approval": True,
                "approval_minimum": 2,
                "approver_ids": [
                    Command.create({"user_id": self.user_mgr.id, "required": True}),
                    Command.create({"user_id": self.user_opt_a.id, "required": False}),
                ],
            }
        )

    def test_a9_sequence_default_approvers_and_submission_guards(self) -> None:
        category = self._make_contract_category()
        self.assertTrue(category.sequence_id)
        self.assertEqual(category.sequence_id.prefix, "TCT-")

        # Automated sequence + deduplicated manager (stays required=True)
        req = (
            self.env["approval.request"]
            .with_user(self.user_requester)
            .create(
                {
                    "category_id": category.id,
                    "partner_id": self.partner.id,
                    "reference": "REF-900",
                    "amount": 12500.0,
                }
            )
        )
        self.assertEqual(req.name, "TCT-00001")
        self.assertEqual(req.request_status, "new")
        self.assertEqual(req.approver_ids.mapped("user_id"), self.user_mgr | self.user_opt_a)
        mgr_line = req.approver_ids.filtered(lambda row: row.user_id == self.user_mgr)
        self.assertTrue(mgr_line.required)
        self.assertIn(self.user_requester.partner_id, req.message_partner_ids)

        # Guard 1: missing required document
        with self.assertRaises(UserError):
            req.with_user(self.user_requester).action_confirm()

        # Guard 2a: requester has no employee manager
        req_no_mgr = self.env["approval.request"].create(
            {
                "category_id": category.id,
                "request_owner_id": self.user_solo.id,
                "partner_id": self.partner.id,
                "reference": "REF-901",
            }
        )
        self._attach_pdf(req_no_mgr)
        with self.assertRaises(UserError):
            req_no_mgr.action_confirm()

        # Guard 2b: manager lacks a linked user account
        req_unlinked = self.env["approval.request"].create(
            {
                "category_id": category.id,
                "request_owner_id": self.user_orphan.id,
                "partner_id": self.partner.id,
                "reference": "REF-902",
            }
        )
        self._attach_pdf(req_unlinked)
        with self.assertRaises(UserError):
            req_unlinked.action_confirm()

        # Guard 2c: manager removed from approvers list
        req_removed = self.env["approval.request"].create(
            {
                "category_id": category.id,
                "request_owner_id": self.user_requester.id,
                "partner_id": self.partner.id,
                "reference": "REF-903",
                "approver_ids": [
                    Command.create({"user_id": self.user_opt_a.id, "required": False}),
                    Command.create({"user_id": self.user_opt_b.id, "required": False}),
                ],
            }
        )
        self._attach_pdf(req_removed)
        with self.assertRaises(UserError):
            req_removed.action_confirm()

        # Guard 3: fewer approvers than minimum
        req_short = self.env["approval.request"].create(
            {
                "category_id": category.id,
                "request_owner_id": self.user_requester.id,
                "partner_id": self.partner.id,
                "reference": "REF-904",
                "approver_ids": [Command.create({"user_id": self.user_mgr.id, "required": True})],
            }
        )
        self._attach_pdf(req_short)
        with self.assertRaises(UserError):
            req_short.action_confirm()

        # Valid submission after attaching document
        att_ids = req.with_user(self.user_requester).action_attach_files(
            [{"name": "contract.pdf", "datas": self.pdf_b64, "mimetype": "application/pdf"}]
        )
        self.assertEqual(len(att_ids), 1)
        self.assertEqual(req.attachment_number, 1)
        self.assertEqual(req.message_main_attachment_id.id, att_ids[0])

        req.with_user(self.user_requester).action_confirm()
        self.assertEqual(req.request_status, "pending")
        self.assertTrue(req.date_confirmed)
        self.assertEqual(set(req.approver_ids.mapped("status")), {"pending"})

        approval_type = self.env.ref("approvals.mail_activity_data_approval")
        activities = self.env["mail.activity"].search(
            [
                ("approval_request_id", "=", req.id),
                ("activity_type_id", "=", approval_type.id),
            ]
        )
        self.assertEqual(len(activities), 2)
        self.assertEqual(activities.mapped("user_id"), self.user_mgr | self.user_opt_a)
        for act in activities:
            self.assertEqual(act.approver_id.user_id, act.user_id)
            self.assertEqual(act.approver_id.status, "pending")

        # Verify Store payload serialization for frontend activity widgets
        store = Store()
        store.add(activities, "_store_activity_fields")
        payload = store.as_dict()
        self.assertIn("approval.approver", payload)
        self.assertEqual(len(payload["approval.approver"]), 2)

        # Generic To-Do activity on the same request must NOT link approver_id
        todo_type = self.env.ref("mail.mail_activity_data_todo")
        todo_act = req.activity_schedule(activity_type_id=todo_type.id, user_id=self.user_mgr.id)
        self.assertFalse(todo_act.approver_id)

        # Updating category prefix & company keeps sequence synchronized
        category.write({"sequence_code": "CTR-"})
        self.assertEqual(category.sequence_id.prefix, "CTR-")
        self.assertEqual(category.with_user(self.user_mgr).request_to_validate_count, 1)

    def test_a10_parallel_threshold_withdraw_refuse_and_force_approval(self) -> None:
        category = self.env["approval.category"].create(
            {"name": "Parallel Matrix Category", "approval_minimum": 2}
        )
        req = self.env["approval.request"].create(
            {
                "name": "Expansion Budget",
                "category_id": category.id,
                "request_owner_id": self.user_requester.id,
                "approver_ids": [
                    Command.create({"user_id": self.user_mgr.id, "required": True}),
                    Command.create({"user_id": self.user_opt_a.id, "required": False}),
                    Command.create({"user_id": self.user_opt_b.id, "required": False}),
                ],
            }
        )
        req.with_user(self.user_requester).action_confirm()
        self.assertEqual(req.request_status, "pending")

        # Optional A approves -> still pending (1/2, required still pending)
        req.with_user(self.user_opt_a).action_approve()
        self.assertEqual(req.request_status, "pending")
        self.assertEqual(req.with_user(self.user_opt_a).user_status, "approved")

        # Optional B approves -> still pending (2/2, required still pending)
        req.with_user(self.user_opt_b).action_approve()
        self.assertEqual(req.request_status, "pending")

        # Required Manager approves -> immediately Approved + owner notified + activities cleared
        msg_count_before = len(req.message_ids)
        req.with_user(self.user_mgr).action_approve()
        self.assertEqual(req.request_status, "approved")
        self.assertGreater(len(req.message_ids), msg_count_before)
        approval_type = self.env.ref("approvals.mail_activity_data_approval")
        remaining = self.env["mail.activity"].search(
            [
                ("res_model", "=", "approval.request"),
                ("res_id", "=", req.id),
                ("activity_type_id", "=", approval_type.id),
            ]
        )
        self.assertFalse(remaining)

        # Officer A withdraws -> Manager + Officer B still satisfy >= 2 & Required -> stays Approved
        req.with_user(self.user_opt_a).action_withdraw()
        self.assertEqual(req.with_user(self.user_opt_a).user_status, "pending")
        self.assertEqual(req.request_status, "approved")

        # Officer B also withdraws -> only Manager left (1 < 2) -> drops to Submitted
        req.with_user(self.user_opt_b).action_withdraw()
        self.assertEqual(req.request_status, "pending")
        reopened_acts = self.env["mail.activity"].search(
            [
                ("res_model", "=", "approval.request"),
                ("res_id", "=", req.id),
                ("user_id", "=", self.user_opt_b.id),
                ("activity_type_id", "=", approval_type.id),
            ]
        )
        self.assertEqual(len(reopened_acts), 1)

        # Single optional refusal immediately transitions second request to Refused
        req_ref = self.env["approval.request"].create(
            {
                "name": "Software Renewal",
                "category_id": category.id,
                "request_owner_id": self.user_requester.id,
                "approver_ids": [
                    Command.create({"user_id": self.user_mgr.id, "required": True}),
                    Command.create({"user_id": self.user_opt_a.id, "required": False}),
                ],
            }
        )
        req_ref.action_confirm()
        opt_line = req_ref.approver_ids.filtered(lambda row: row.user_id == self.user_opt_a)
        opt_line.with_user(self.user_opt_a).action_refuse()
        self.assertEqual(req_ref.request_status, "refused")
        leftover = self.env["mail.activity"].search(
            [
                ("res_model", "=", "approval.request"),
                ("res_id", "=", req_ref.id),
                ("activity_type_id", "=", approval_type.id),
            ]
        )
        self.assertFalse(leftover)

        # Regular user cannot invoke Force Approval
        with self.assertRaises(AccessError):
            req_ref.with_user(self.user_opt_b)._action_force_approval()

        # Officer forces approval on both Refused and Submitted requests
        (req | req_ref).with_user(self.user_opt_a)._action_force_approval()
        self.assertEqual(req.request_status, "approved")
        self.assertEqual(req_ref.request_status, "approved")
        self.assertEqual(set(req_ref.approver_ids.mapped("status")), {"approved"})
        self.assertTrue(
            any("Force approval" in (msg.body or "") for msg in req_ref.message_ids),
            "Expected officer override note in chatter",
        )

    def test_a11_security_locks_cancel_draft_and_constraints(self) -> None:
        category = self.env["approval.category"].create(
            {"name": "Equipment Loan", "has_period": "optional", "has_product": "optional"}
        )

        # Category validation rules
        with self.assertRaises(ValidationError):
            category.write({"approval_minimum": 0})
        with self.assertRaises(ValidationError):
            category.write(
                {
                    "approval_minimum": 1,
                    "approver_ids": [
                        Command.create({"user_id": self.user_mgr.id, "required": True}),
                        Command.create({"user_id": self.user_opt_a.id, "required": True}),
                    ],
                }
            )
        with (
            mute_logger("odoo.sql_db"),
            self.assertRaises((ValidationError, IntegrityError)),
            self.cr.savepoint(),
        ):
            category.write(
                {
                    "approver_ids": [
                        Command.create({"user_id": self.user_mgr.id, "required": False}),
                        Command.create({"user_id": self.user_mgr.id, "required": False}),
                    ]
                }
            )
        with self.assertRaises(ValidationError):
            category.write({"automated_sequence": True, "sequence_code": "   "})

        # Non-blocking overflow amber warning
        category.write({"approval_minimum": 3, "manager_approval": False})
        self.assertTrue(category.invalid_minimum)
        self.assertTrue(category.invalid_minimum_warning)
        category.write({"approval_minimum": 1, "manager_approval": True})
        self.assertFalse(category.invalid_minimum)
        category.write({"manager_approval": False})

        # Period validation: start > end
        now = fields.Datetime.now()
        with self.assertRaises(ValidationError):
            self.env["approval.request"].create(
                {
                    "name": "Bad Dates",
                    "category_id": category.id,
                    "date_start": now + timedelta(days=3),
                    "date_end": now,
                }
            )

        # Direct status creation guard for non-admin
        with self.assertRaises(AccessError):
            self.env["approval.request"].with_user(self.user_requester).create(
                {"name": "Sneaky", "category_id": category.id, "request_status": "approved"}
            )

        req = self.env["approval.request"].create(
            {
                "name": "Trip Request",
                "category_id": category.id,
                "request_owner_id": self.user_requester.id,
                "approver_ids": [Command.create({"user_id": self.user_mgr.id, "required": True})],
                "product_line_ids": [
                    Command.create({"product_id": self.product_a.id, "quantity": 2.0})
                ],
            }
        )
        # Product line description & UoM auto-fill
        pline = req.product_line_ids[0]
        self.assertEqual(pline.description, "USB-C Docking Hub Pro")
        self.assertEqual(pline.product_uom_id, self.product_a.uom_id)

        # Duplicate request approver check
        with (
            mute_logger("odoo.sql_db"),
            self.assertRaises((ValidationError, IntegrityError)),
            self.cr.savepoint(),
        ):
            req.write({"approver_ids": [Command.create({"user_id": self.user_mgr.id})]})

        # Approver cannot be reassigned to another request
        other_req = self.env["approval.request"].create(
            {"name": "Other Req", "category_id": category.id}
        )
        with self.assertRaises(AccessError):
            req.approver_ids[0].write({"request_id": other_req.id})

        # Regular approver cannot remove themselves from saved line
        with self.assertRaises(AccessError):
            req.approver_ids[0].with_user(self.user_mgr).write({"user_id": self.user_opt_b.id})

        att = self._attach_pdf(req, "supporting.pdf")
        req.with_user(self.user_requester).action_confirm()

        # Non-admin owner cannot directly write approved/refused
        with self.assertRaises(AccessError):
            req.with_user(self.user_requester).write({"request_status": "approved"})
        with self.assertRaises(AccessError):
            req.with_user(self.user_requester).write({"request_status": "refused"})

        # Non-admin owner cannot edit fields or product lines while Submitted
        with self.assertRaises(AccessError):
            req.with_user(self.user_requester).write({"location": "Geneva"})
        with self.assertRaises(AccessError):
            pline.with_user(self.user_requester).write({"quantity": 5.0})

        # Self-approval guard even if owner appears in approver lines
        self_req = self.env["approval.request"].create(
            {
                "name": "Self Check",
                "category_id": category.id,
                "request_owner_id": self.user_requester.id,
                "approver_ids": [
                    Command.create({"user_id": self.user_requester.id, "required": True})
                ],
            }
        )
        self_req.action_confirm()
        with self.assertRaises(AccessError):
            self_req.with_user(self.user_requester).action_approve()

        # Cancel & Back To Draft flow
        req.with_user(self.user_requester).action_cancel()
        self.assertEqual(req.request_status, "cancel")
        self.assertEqual(set(req.approver_ids.mapped("status")), {"cancel"})

        # Attachment locked on Canceled request
        with self.assertRaises(UserError):
            att.unlink()
        with self.assertRaises(UserError):
            att.write({"res_model": "res.partner", "res_id": self.partner.id})

        # Non-officer owner cannot reset to draft; assigned approver can
        with self.assertRaises(AccessError):
            req.with_user(self.user_requester).action_draft()
        req.with_user(self.user_mgr).action_draft()
        self.assertEqual(req.request_status, "new")
        req.with_user(self.user_requester).write({"location": "Vienna"})
        self.assertEqual(req.location, "Vienna")

        # Approve -> verify attachment lock & deletion block (archive succeeds)
        req.with_user(self.user_requester).action_confirm()
        req.with_user(self.user_mgr).action_approve()
        self.assertEqual(req.request_status, "approved")
        with self.assertRaises(UserError):
            att.unlink()
        with self.assertRaises(UserError):
            req.with_user(self.user_admin_app).unlink()
        req.with_user(self.user_admin_app).action_archive()
        self.assertFalse(req.active)

        # Deleting a canceled request cleanly cascades its attachment
        cancel_req = self.env["approval.request"].create(
            {
                "name": "Disposable Request",
                "category_id": category.id,
                "request_owner_id": self.user_requester.id,
                "approver_ids": [Command.create({"user_id": self.user_mgr.id, "required": True})],
            }
        )
        cancel_att = self._attach_pdf(cancel_req, "temp.pdf")
        cancel_req.action_confirm()
        cancel_req.action_cancel()
        cancel_req.with_user(self.user_requester).unlink()
        self.assertFalse(cancel_att.exists())

        # Built-in Approval activity type cannot be deleted
        approval_type = self.env.ref("approvals.mail_activity_data_approval")
        with self.assertRaises(UserError):
            approval_type.unlink()

        # Multi-company isolation check
        sister_cat = self.env["approval.category"].create(
            {"name": "Sister Category", "company_id": self.other_company.id}
        )
        visible_ids = (
            self.env["approval.category"]
            .with_user(self.user_requester)
            .with_context(allowed_company_ids=[self.company.id])
            .search([])
            .ids
        )
        self.assertNotIn(sister_cat.id, visible_ids)

        # Helper window actions return well-formed dicts
        self.assertEqual(category.create_request()["res_model"], "approval.request")
        self.assertEqual(category.action_open_to_review()["res_model"], "approval.request")
        expected_att_model = (
            "documents.document"
            if self.env["ir.module.module"]
            .sudo()
            .search_count([("name", "=", "documents_approvals"), ("state", "=", "installed")])
            else "ir.attachment"
        )
        self.assertEqual(req.action_get_attachment_view()["res_model"], expected_att_model)

    def test_a12_pdf_report_rendering(self) -> None:
        category = self.env["approval.category"].create(
            {
                "name": "Capital Hardware",
                "has_partner": "optional",
                "has_period": "optional",
                "has_location": "optional",
                "has_amount": "optional",
                "has_reference": "optional",
                "has_product": "optional",
                "has_quantity": "optional",
            }
        )
        req = self.env["approval.request"].create(
            {
                "name": "Lab Workstation Refresh",
                "category_id": category.id,
                "request_owner_id": self.user_requester.id,
                "partner_id": self.partner.id,
                "date_start": datetime(2026, 12, 10, 9, 0, 0),
                "date_end": datetime(2026, 12, 20, 17, 0, 0),
                "location": "Bern Innovation Wing",
                "amount": 9450.5,
                "reference": "PO-2026-771",
                "reason": "<p>Replacing aging test benches prior to Q1 release cycle.</p>",
                "approver_ids": [
                    Command.create({"user_id": self.user_mgr.id, "required": True}),
                    Command.create({"user_id": self.user_opt_a.id, "required": False}),
                ],
                "product_line_ids": [
                    Command.create({"product_id": self.product_a.id, "quantity": 3.0}),
                    Command.create({"product_id": self.product_b.id, "quantity": 2.0}),
                ],
            }
        )
        self._attach_pdf(req, "workstation_quote.pdf")
        req.action_confirm()
        req.with_user(self.user_mgr).action_approve()
        self.assertEqual(req.request_status, "approved")

        report_action = self.env.ref("approvals.action_report_approval_request")
        html_bytes, _fmt = report_action._render_qweb_html(report_action.report_name, [req.id])
        html = html_bytes.decode("utf-8")
        for expected in (
            "Capital Hardware",
            "Lab Workstation Refresh",
            "Alice Requester",
            "Bruno Manager",
            "Alpine Supply Co",
            "Bern Innovation Wing",
            "PO-2026-771",
            "USB-C Docking Hub Pro",
            "Monitor Arm",
            "Replacing aging test benches",
            "workstation_quote.pdf",
            "Approved",
            "\u2713",
        ):
            self.assertIn(expected, html)

        self.assertEqual(report_action.report_type, "qweb-pdf")
        pdf_bytes, fmt = report_action._render_qweb_pdf(report_action.report_name, [req.id])
        self.assertIn(fmt, ("pdf", "html"))
        if fmt == "pdf":
            self.assertTrue(pdf_bytes.startswith(b"%PDF"))
        else:
            self.assertIn(b"Capital Hardware", pdf_bytes)
        self.assertGreater(len(pdf_bytes), 500)
