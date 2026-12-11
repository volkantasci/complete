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
