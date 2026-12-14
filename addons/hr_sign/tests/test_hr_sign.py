# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64

from odoo import Command
from odoo.addons.sign.models.sign_pdf_utils import generate_sample_contract_pdf
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


def _make_sign_template(env, name, roles):
    b64 = base64.b64encode(generate_sample_contract_pdf(name)).decode("ascii")
    res = env["sign.template"].create_from_attachment_data(
        [{"name": f"{name}.pdf", "datas": b64}], name=name
    )
    tpl = env["sign.template"].browse(res["id"])
    doc = tpl.document_ids[:1]
    sig_type = env.ref("sign.sign_item_type_signature")
    for idx, role in enumerate(roles):
        env["sign.item"].create(
            {
                "document_id": doc.id,
                "type_id": sig_type.id,
                "responsible_id": role.id,
                "page": 1,
                "posX": 0.15 + idx * 0.35,
                "posY": 0.72,
                "width": 0.22,
                "height": 0.06,
                "required": True,
            }
        )
    return tpl


@tagged("post_install", "-at_install")
class TestHrSign(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.hr_mgr = cls.env["res.users"].create(
            {
                "name": "HR Manager E4",
                "login": "hr_mgr_sign_e4",
                "email": "hr_mgr_sign_e4@example.com",
                "group_ids": [Command.set([cls.env.ref("hr.group_hr_manager").id])],
            }
        )
        cls.other_user = cls.env["res.users"].create(
            {
                "name": "Regular Peer E4",
                "login": "peer_sign_e4",
                "email": "peer_sign_e4@example.com",
                "group_ids": [Command.set([cls.env.ref("base.group_user").id])],
            }
        )
        cls.emp = cls.env["hr.employee"].create(
            {
                "name": "Claire Bennett E4",
                "work_email": "claire.work@example.com",
                "private_email": False,
            }
        )
        cls.role_emp = cls.env.ref("hr_sign.sign_item_role_employee_signatory")
        cls.role_hr = cls.env.ref("hr_sign.sign_item_role_job_responsible")
        cls.tpl_one = _make_sign_template(cls.env, "Policy Ack E4", [cls.role_emp])
        cls.tpl_two = _make_sign_template(
            cls.env, "Employment Contract E4", [cls.role_emp, cls.role_hr]
        )
        (cls.tpl_one | cls.tpl_two).write({"authorized_ids": [Command.link(cls.hr_mgr.id)]})

    def test_hr_sign_wizard_dedup_guard_and_plan(self):
        self.assertTrue(self.hr_mgr.has_group("sign.group_sign_user"))
        self.assertTrue(self.env.ref("hr_sign.sign_item_role_default").exists())

        # Missing private email returns danger notification without creating request
        wiz_missing = (
            self.env["hr.contract.sign.document.wizard"]
            .with_user(self.hr_mgr)
            .create(
                {
                    "employee_ids": [Command.set([self.emp.id])],
                    "sign_template_ids": [Command.set([self.tpl_two.id])],
                    "employee_role_id": self.role_emp.id,
                    "responsible_id": self.hr_mgr.id,
                    "mail_to": "private",
                }
            )
        )
        toast = wiz_missing.validate_signature()
        self.assertEqual(toast["tag"], "display_notification")
        self.assertEqual(toast["params"]["type"], "danger")
        self.assertEqual(self.emp.sign_request_count, 0)

        # Valid work email with 2-role template links employee + active version (dedup == 1)
        wiz_ok = (
            self.env["hr.contract.sign.document.wizard"]
            .with_user(self.hr_mgr)
            .create(
                {
                    "employee_ids": [Command.set([self.emp.id])],
                    "sign_template_ids": [Command.set([self.tpl_two.id])],
                    "employee_role_id": self.role_emp.id,
                    "responsible_id": self.hr_mgr.id,
                    "mail_to": "work",
                    "subject": "Welcome Contract E4",
                }
            )
        )
        wiz_ok.validate_signature()
        self.emp.invalidate_recordset(["sign_request_ids", "sign_request_count"])
        self.assertEqual(self.emp.sign_request_count, 1)
        req = self.emp.sign_request_ids[:1]
        self.assertEqual(
            set(req.request_item_ids.mapped("role_id").ids), {self.role_emp.id, self.role_hr.id}
        )

        # Deleting contract version with active signature request is blocked
        active_ver = self.emp.current_version_id or self.emp.version_id
        self.assertIn(req, active_ver.sign_request_ids)
        with self.assertRaises(ValidationError):
            active_ver.unlink()

        # Single-signer HR Responsible mode auto-manages CC and exposes Sign Now
        wiz_single = (
            self.env["hr.contract.sign.document.wizard"]
            .with_user(self.hr_mgr)
            .new(
                {
                    "employee_ids": [Command.set([self.emp.id])],
                    "sign_template_ids": [Command.set([self.tpl_one.id])],
                    "signing_employee": "hr_responsible",
                    "responsible_id": self.hr_mgr.id,
                }
            )
        )
        wiz_single._onchange_cc_partner_ids()
        self.assertTrue(wiz_single.show_sign_now)
        if self.emp.work_contact_id:
            self.assertIn(self.emp.work_contact_id.id, wiz_single.cc_partner_ids._origin.ids)
        wiz_single.signing_employee = "employee"
        wiz_single._onchange_cc_partner_ids()
        self.assertFalse(wiz_single.show_sign_now)
        if self.emp.work_contact_id:
            self.assertNotIn(self.emp.work_contact_id.id, wiz_single.cc_partner_ids._origin.ids)

        # Activity plan with sign_request template automatically sends signature request
        act_type = self.env["mail.activity.type"].create(
            {
                "name": "Sign Doc Plan E4",
                "category": "sign_request",
                "default_sign_template_id": self.tpl_one.id,
            }
        )
        plan = self.env["mail.activity.plan"].create(
            {
                "name": "Onboarding Sign Plan E4",
                "res_model": "hr.employee",
                "template_ids": [
                    Command.create(
                        {
                            "activity_type_id": act_type.id,
                            "default_sign_template_id": self.tpl_one.id,
                            "employee_role_id": self.role_emp.id,
                            "summary": "Sign Policy",
                        }
                    )
                ],
            }
        )
        sched = (
            self.env["mail.activity.schedule"]
            .with_user(self.hr_mgr)
            .create(
                {
                    "res_model": "hr.employee",
                    "res_ids": str([self.emp.id]),
                    "plan_id": plan.id,
                }
            )
        )
        sched.action_schedule_plan()
        self.emp.invalidate_recordset(["sign_request_ids", "sign_request_count"])
        self.assertEqual(self.emp.sign_request_count, 2)

        # Unauthorized peer cannot open Claire's signature requests
        with self.assertRaises(AccessError):
            self.emp.with_user(self.other_user).open_employee_sign_requests()

    def test_hr_employee_public_sign_fields_non_hr_user(self):
        # Claire gets one signature request through the HR manager wizard
        wiz_emp = (
            self.env["hr.contract.sign.document.wizard"]
            .with_user(self.hr_mgr)
            .create(
                {
                    "employee_ids": [Command.set([self.emp.id])],
                    "sign_template_ids": [Command.set([self.tpl_one.id])],
                    "employee_role_id": self.role_emp.id,
                    "responsible_id": self.hr_mgr.id,
                    "mail_to": "work",
                }
            )
        )
        wiz_emp.validate_signature()
        self.emp.invalidate_recordset(["sign_request_ids", "sign_request_count"])
        self.assertEqual(self.emp.sign_request_count, 1)

        # The peer user owns an employee record that also carries a signature
        # request, so reading the public fields exercises the "own user"
        # branch of the computes: the branch that used to fail for non-HR
        # users with "Failed to write field hr.employee.public.sign_request_ids".
        peer_emp = self.env["hr.employee"].create(
            {
                "name": "Peer Own E4",
                "work_email": "peer.own@example.com",
                "user_id": self.other_user.id,
            }
        )
        wiz_peer = (
            self.env["hr.contract.sign.document.wizard"]
            .with_user(self.hr_mgr)
            .create(
                {
                    "employee_ids": [Command.set([peer_emp.id])],
                    "sign_template_ids": [Command.set([self.tpl_one.id])],
                    "employee_role_id": self.role_emp.id,
                    "responsible_id": self.hr_mgr.id,
                    "mail_to": "work",
                }
            )
        )
        wiz_peer.validate_signature()
        peer_emp.invalidate_recordset(["sign_request_ids", "sign_request_count"])
        self.assertEqual(peer_emp.sign_request_count, 1)

        emp_public = self.env["hr.employee.public"].search([("employee_id", "=", self.emp.id)])
        peer_public = self.env["hr.employee.public"].search([("employee_id", "=", peer_emp.id)])
        self.assertTrue(emp_public)
        self.assertTrue(peer_public)

        # Non-HR user reading another employee's public record: no error, and
        # Claire's request stays private (count 0, empty ids).
        other_web = emp_public.with_user(self.other_user).web_read(
            {"name": {}, "sign_request_count": {}}
        )
        self.assertEqual(other_web[0]["sign_request_count"], 0)
        other_read = emp_public.with_user(self.other_user).read(
            ["sign_request_count", "sign_request_ids"]
        )
        self.assertEqual(other_read[0]["sign_request_count"], 0)
        self.assertEqual(other_read[0]["sign_request_ids"], [])

        # Non-HR user reading their own public record: no error, own count visible.
        own_web = peer_public.with_user(self.other_user).web_read(
            {"name": {}, "sign_request_count": {}}
        )
        self.assertEqual(own_web[0]["sign_request_count"], 1)
        own_read = peer_public.with_user(self.other_user).read(
            ["sign_request_count", "sign_request_ids"]
        )
        self.assertEqual(own_read[0]["sign_request_count"], 1)
        # The peer has no read access on sign.request records (sign ACLs), so
        # the ORM filters the linked ids out of the read value; only the count
        # stays visible. What must not happen is an AccessError here.
        self.assertEqual(own_read[0]["sign_request_ids"], [])

        # HR manager sees Claire's count.
        mgr_web = emp_public.with_user(self.hr_mgr).web_read({"name": {}, "sign_request_count": {}})
        self.assertEqual(mgr_web[0]["sign_request_count"], 1)
