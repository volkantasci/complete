# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests.common import TransactionCase, tagged

SCOPE_PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


@tagged("post_install", "-at_install")
class TestDocumentsProjectSign(TransactionCase):
    def test_sign_action_pinned_and_inherited_on_project_folders(self):
        root = self.env.ref("documents_project.document_project_folder")
        sign_action = self.env.ref("documents_sign.ir_actions_server_create_sign_template_direct")
        self.assertIn(sign_action, root.pinned_action_ids)
        project = self.env["project.project"].create({"name": "Bridge Retrofit Alpha"})
        self.assertIn(sign_action, project.documents_folder_id.pinned_action_ids)

    def test_sign_request_attachment_routes_to_referenced_project_and_task(self):
        project = self.env["project.project"].create({"name": "Harbor Upgrade Beta"})
        task = self.env["project.task"].create({"name": "Sign Off Sheet", "project_id": project.id})
        template = self.env["sign.template"].create({"name": "Handover Form"})
        signer = self.env["res.partner"].create(
            {"name": "Project Signer E2", "email": "proj.signer@example.test"}
        )
        role = self.env["sign.item.role"].search([], limit=1) or self.env["sign.item.role"].create(
            {"name": "Approver"}
        )
        req_project = self.env["sign.request"].create(
            {
                "template_id": template.id,
                "reference": "Handover - Project",
                "reference_doc": f"project.project,{project.id}",
                "request_item_ids": [
                    Command.create(
                        {
                            "partner_id": signer.id,
                            "role_id": role.id,
                            "signer_email": signer.email,
                        }
                    )
                ],
            }
        )
        req_task = self.env["sign.request"].create(
            {
                "template_id": template.id,
                "reference": "Handover - Task",
                "reference_doc": f"project.task,{task.id}",
                "request_item_ids": [
                    Command.create(
                        {
                            "partner_id": signer.id,
                            "role_id": role.id,
                            "signer_email": signer.email,
                        }
                    )
                ],
            }
        )
        att_proj = (
            self.env["ir.attachment"]
            .with_context(no_document=True)
            .create(
                {
                    "name": "handover_proj.pdf",
                    "raw": SCOPE_PDF,
                    "mimetype": "application/pdf",
                    "res_model": "sign.request",
                    "res_id": req_project.id,
                }
            )
        )
        att_task = (
            self.env["ir.attachment"]
            .with_context(no_document=True)
            .create(
                {
                    "name": "handover_task.pdf",
                    "raw": SCOPE_PDF,
                    "mimetype": "application/pdf",
                    "res_model": "sign.request",
                    "res_id": req_task.id,
                }
            )
        )
        self.assertEqual(
            att_proj.get_documents_operation_add_destination(),
            project.documents_folder_id.id,
        )
        self.assertEqual(
            att_task.get_documents_operation_add_destination(),
            project.documents_folder_id.id,
        )
