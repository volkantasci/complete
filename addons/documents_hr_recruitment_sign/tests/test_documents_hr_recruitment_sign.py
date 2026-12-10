# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests.common import TransactionCase, tagged

MINIMAL_OFFER_PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


@tagged("post_install", "-at_install")
class TestDocumentsHrRecruitmentSign(TransactionCase):
    def test_recruitment_folder_pins_applicant_before_sign(self):
        folder = self.env.ref("documents_hr_recruitment.document_recruitment_folder")
        applicant_act = self.env.ref(
            "documents_hr_recruitment.ir_actions_server_create_hr_applicant"
        )
        sign_act = self.env.ref("documents_sign.ir_actions_server_create_sign_template_direct")
        self.assertIn(applicant_act, folder.pinned_action_ids)
        self.assertIn(sign_act, folder.pinned_action_ids)
        ordered = folder.pinned_action_ids.sorted(key=lambda act: (act.sequence, act.id))
        self.assertLess(
            ordered.ids.index(applicant_act.id),
            ordered.ids.index(sign_act.id),
        )

    def test_sign_offer_pdf_targets_recruitment_folder(self):
        folder = self.env.ref("documents_hr_recruitment.document_recruitment_folder")
        tag = self.env.ref("documents_hr_recruitment.documents_tag_recruitment_reserve")
        attachment = self.env["ir.attachment"].create(
            {
                "name": "employment_offer_draft.pdf",
                "raw": MINIMAL_OFFER_PDF,
                "mimetype": "application/pdf",
            }
        )
        document = self.env["documents.document"].create(
            {
                "name": "employment_offer_draft.pdf",
                "type": "binary",
                "attachment_id": attachment.id,
                "folder_id": folder.id,
                "tag_ids": [(6, 0, [tag.id])],
            }
        )
        action = document.document_sign_create_sign_template()
        self.assertEqual(action.get("tag"), "sign.Template")
        template_id = action.get("context", {}).get("id")
        template = self.env["sign.template"].browse(template_id)
        self.assertTrue(template.exists())
        self.assertEqual(template.folder_id, folder)
        self.assertIn(tag, template.documents_tag_ids)
        self.assertIn(document, template.source_document_ids)
