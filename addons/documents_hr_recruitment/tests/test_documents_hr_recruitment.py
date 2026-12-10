# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged

SAMPLE_PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


@tagged("post_install", "-at_install")
class TestDocumentsHrRecruitment(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.folder = cls.env.ref("documents_hr_recruitment.document_recruitment_folder")
        cls.tag = cls.env.ref("documents_hr_recruitment.documents_tag_recruitment_reserve")
        cls.company.write(
            {
                "documents_recruitment_settings": True,
                "recruitment_folder_id": cls.folder.id,
                "recruitment_tag_ids": [Command.set([cls.tag.id])],
            }
        )
        group_user = cls.env.ref("base.group_user")
        cls.interviewer_a = cls.env["res.users"].create(
            {
                "name": "Reviewer Alpha",
                "login": "reviewer_alpha_doc_e2",
                "email": "reviewer.alpha@example.test",
                "group_ids": [Command.set([group_user.id])],
            }
        )
        cls.interviewer_b = cls.env["res.users"].create(
            {
                "name": "Reviewer Beta",
                "login": "reviewer_beta_doc_e2",
                "email": "reviewer.beta@example.test",
                "group_ids": [Command.set([group_user.id])],
            }
        )
        cls.recruiter_user = cls.env["res.users"].create(
            {
                "name": "Lead Recruiter E2",
                "login": "lead_recruiter_doc_e2",
                "email": "lead.recruiter@example.test",
                "group_ids": [Command.set([group_user.id])],
            }
        )
        cls.recruiter_emp = cls.env["hr.employee"].create(
            {
                "name": "Lead Recruiter E2",
                "user_id": cls.recruiter_user.id,
            }
        )

    def test_applicant_cv_centralization_and_reviewer_acl(self):
        job = self.env["hr.job"].create({"name": "Backend Systems Engineer"})
        applicant = self.env["hr.applicant"].create(
            {
                "partner_name": "Nadia Kaya",
                "job_id": job.id,
                "recruiter_id": self.recruiter_emp.id,
                "interviewer_ids": [Command.set([self.interviewer_a.id])],
            }
        )
        att_cv = self.env["ir.attachment"].create(
            {
                "name": "nadia_kaya_resume.pdf",
                "raw": SAMPLE_PDF,
                "mimetype": "application/pdf",
                "res_model": "hr.applicant",
                "res_id": applicant.id,
            }
        )
        att_jd = self.env["ir.attachment"].create(
            {
                "name": "backend_role_brief.pdf",
                "raw": SAMPLE_PDF,
                "mimetype": "application/pdf",
                "res_model": "hr.job",
                "res_id": job.id,
            }
        )
        doc_cv = self.env["documents.document"].search([("attachment_id", "=", att_cv.id)])
        doc_jd = self.env["documents.document"].search([("attachment_id", "=", att_jd.id)])
        self.assertEqual(doc_cv.folder_id, self.folder)
        self.assertIn(self.tag, doc_cv.tag_ids)
        self.assertEqual(doc_jd.folder_id, self.folder)

        job.invalidate_recordset(["document_count"])
        self.assertEqual(job.document_count, 2)
        opened = job.action_open_attachments()
        self.assertEqual(opened.get("res_model"), "documents.document")

        roles = {g.partner_id.id: g.role for g in doc_cv.access_ids}
        self.assertEqual(roles.get(self.recruiter_user.partner_id.id), "view")
        self.assertEqual(roles.get(self.interviewer_a.partner_id.id), "view")

        applicant.write({"interviewer_ids": [Command.set([self.interviewer_b.id])]})
        doc_cv.invalidate_recordset(["access_ids"])
        updated_roles = {g.partner_id.id: g.role for g in doc_cv.access_ids}
        self.assertNotIn(self.interviewer_a.partner_id.id, updated_roles)
        self.assertEqual(updated_roles.get(self.interviewer_b.partner_id.id), "view")

    def test_create_applicant_from_document_and_guards(self):
        att = self.env["ir.attachment"].create(
            {
                "name": "kerem_demir_cv.pdf",
                "raw": SAMPLE_PDF,
                "mimetype": "application/pdf",
            }
        )
        doc = self.env["documents.document"].create(
            {
                "name": "kerem_demir_cv.pdf",
                "type": "binary",
                "attachment_id": att.id,
                "folder_id": self.folder.id,
            }
        )
        action = doc.document_hr_recruitment_create_hr_applicant()
        self.assertEqual(action["res_model"], "hr.applicant")
        self.assertEqual(action["view_mode"], "form")
        created_app = self.env["hr.applicant"].browse(action["res_id"])
        self.assertEqual(created_app.partner_name, "kerem_demir_cv")
        self.assertEqual(doc.res_model, "hr.applicant")
        self.assertEqual(doc.res_id, created_app.id)

        second_action = doc.document_hr_recruitment_create_hr_applicant()
        second_app = self.env["hr.applicant"].browse(second_action["res_id"])
        self.assertNotEqual(second_app, created_app)
        self.assertEqual(doc.res_id, created_app.id)
        cloned_doc = self.env["documents.document"].search(
            [("res_model", "=", "hr.applicant"), ("res_id", "=", second_app.id)]
        )
        self.assertEqual(len(cloned_doc), 1)

        with self.assertRaises(UserError):
            self.folder.document_hr_recruitment_create_hr_applicant()

    def test_toggle_recruitment_centralization_restores_default_folder(self):
        self.company.write({"documents_recruitment_settings": False})
        self.assertFalse(self.company.recruitment_folder_id)
        self.company.write({"documents_recruitment_settings": True})
        self.assertEqual(self.company.recruitment_folder_id, self.folder)
