# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64

from odoo import Command
from odoo.addons.sign.models.sign_pdf_utils import generate_sample_contract_pdf
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHrRecruitmentSign(TransactionCase):
    def test_applicant_two_role_sign_default_signer_and_hire_transfer(self):
        recruiter = self.env["res.users"].create(
            {
                "name": "Recruiter E4",
                "login": "recruiter_sign_e4",
                "email": "recruiter_sign_e4@example.com",
                "group_ids": [
                    Command.set(
                        [
                            self.env.ref("hr_recruitment.group_hr_recruitment_user").id,
                            self.env.ref("hr.group_hr_manager").id,
                        ]
                    )
                ],
            }
        )
        self.assertTrue(recruiter.has_group("sign.group_sign_user"))
        role_emp = self.env.ref("hr_sign.sign_item_role_employee_signatory")
        role_hr = self.env.ref("hr_sign.sign_item_role_job_responsible")
        b64 = base64.b64encode(generate_sample_contract_pdf("Offer Letter E4")).decode("ascii")
        created = self.env["sign.template"].create_from_attachment_data(
            [{"name": "Offer Letter E4.pdf", "datas": b64}], name="Offer Letter E4"
        )
        tpl = self.env["sign.template"].browse(created["id"])
        tpl.write({"authorized_ids": [Command.link(recruiter.id)]})
        sig_type = self.env.ref("sign.sign_item_type_signature")
        for idx, role in enumerate((role_emp, role_hr)):
            self.env["sign.item"].create(
                {
                    "document_id": tpl.document_ids[:1].id,
                    "type_id": sig_type.id,
                    "responsible_id": role.id,
                    "page": 1,
                    "posX": 0.15 + idx * 0.35,
                    "posY": 0.72,
                    "width": 0.2,
                    "height": 0.06,
                }
            )
        cand_partner = self.env["res.partner"].create(
            {"name": "Maya Lin E4", "email": "maya.lin.e4@example.com"}
        )
        applicant = self.env["hr.applicant"].create(
            {
                "partner_name": "Maya Lin E4",
                "email_from": "maya.lin.e4@example.com",
                "partner_id": cand_partner.id,
            }
        )
        wiz = (
            self.env["hr.recruitment.sign.document.wizard"]
            .with_user(recruiter)
            .create(
                {
                    "applicant_ids": [Command.set([applicant.id])],
                    "sign_template_ids": [Command.set([tpl.id])],
                    "applicant_role_id": role_emp.id,
                    "responsible_id": recruiter.id,
                    "subject": "Offer Letter Signature",
                }
            )
        )
        wiz.validate_signature()
        req = self.env["sign.request"].search(
            [("reference_doc", "=", f"hr.applicant,{applicant.id}")], limit=1
        )
        self.assertTrue(req)
        role_partner_map = {ri.role_id.id: ri.partner_id.id for ri in req.request_item_ids}
        self.assertEqual(
            role_partner_map, {role_emp.id: cand_partner.id, role_hr.id: recruiter.partner_id.id}
        )
        self.assertEqual(applicant.sign_request_count, 1)

        # Generic Send Signature Request modal pre-fills applicant partner
        defaults = (
            self.env["sign.send.request"]
            .with_context(
                default_template_id=tpl.id, default_reference_doc=f"hr.applicant,{applicant.id}"
            )
            .default_get(["template_id", "signer_ids", "signer_id"])
        )
        default_partners = [cmd[2]["partner_id"] for cmd in defaults.get("signer_ids") or []]
        self.assertIn(cand_partner.id, default_partners)

        # Hiring applicant copies signature request onto new Employee
        action = applicant.create_employee_from_applicant()
        employee = self.env["hr.employee"].browse(action["res_id"])
        self.assertIn(req, employee.sign_request_ids)

    def test_r21_applicant_sign_button_group_or_condition(self):
        from lxml import etree

        raw_view = self.env.ref("hr_recruitment_sign.hr_applicant_sign_view_form")
        raw_button = etree.fromstring(raw_view.arch).xpath(
            "//button[@name='open_applicant_sign_requests']"
        )
        self.assertEqual(len(raw_button), 1)
        groups = (raw_button[0].get("groups") or "").split(",")
        self.assertEqual(
            set(groups),
            {"sign.group_sign_user", "hr_recruitment.group_hr_recruitment_user"},
            "The signature button must require Sign User OR Recruitment User",
        )
        self.assertEqual(raw_button[0].get("type"), "object")
        self.assertEqual(raw_button[0].get("invisible"), "sign_request_count == 0")

        base_user_group = self.env.ref("base.group_user")
        recruitment_group = self.env.ref("hr_recruitment.group_hr_recruitment_user")
        sign_group = self.env.ref("sign.group_sign_user")

        def _make_user(login, groups):
            return self.env["res.users"].create(
                {
                    "name": login,
                    "login": login,
                    "email": f"{login}@example.test",
                    "group_ids": [Command.set([g.id for g in groups])],
                }
            )

        # Recruitment user (implies Sign User) sees the button with its count field.
        recruiter = _make_user("r21_recruiter", [base_user_group, recruitment_group])
        self.assertTrue(recruiter.has_group("hr_recruitment.group_hr_recruitment_user"))
        recruiter_arch = self.env["hr.applicant"].with_user(recruiter).get_view(
            view_type="form"
        )["arch"]
        recruiter_buttons = etree.fromstring(recruiter_arch).xpath(
            "//button[@name='open_applicant_sign_requests']"
        )
        self.assertEqual(len(recruiter_buttons), 1)
        button = recruiter_buttons[0]
        self.assertEqual(button.get("type"), "object")
        self.assertEqual(button.xpath(".//i/@data-icon"), ["edit"])
        self.assertEqual(button.get("invisible"), "sign_request_count == 0")
        statinfo = button.xpath(".//field[@name='sign_request_count']")
        self.assertEqual(len(statinfo), 1)
        self.assertEqual(statinfo[0].get("widget"), "statinfo")
        self.assertEqual(statinfo[0].get("string"), "Signature Requests")

        # A recruitment interviewer with applicant read access but neither Sign User
        # nor Recruitment User rights does not see the button at all.
        interviewer_group = self.env.ref("hr_recruitment.group_hr_recruitment_interviewer")
        plain_user = _make_user("r21_plain", [base_user_group, interviewer_group])
        self.assertFalse(plain_user.has_group("hr_recruitment.group_hr_recruitment_user"))
        self.assertFalse(plain_user.has_group("sign.group_sign_user"))
        plain_arch = self.env["hr.applicant"].with_user(plain_user).get_view(
            view_type="form"
        )["arch"]
        self.assertFalse(
            etree.fromstring(plain_arch).xpath(
                "//button[@name='open_applicant_sign_requests']"
            ),
            "A user without Sign User or Recruitment User must not see the signature button",
        )

        # A Sign User without Recruitment User (an Interviewer for record read
        # access) still sees the button.
        sign_user = _make_user(
            "r21_sign", [base_user_group, interviewer_group, sign_group]
        )
        self.assertFalse(sign_user.has_group("hr_recruitment.group_hr_recruitment_user"))
        sign_arch = self.env["hr.applicant"].with_user(sign_user).get_view(
            view_type="form"
        )["arch"]
        self.assertTrue(
            etree.fromstring(sign_arch).xpath("//button[@name='open_applicant_sign_requests']")
        )
