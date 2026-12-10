# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHubDocumentsApprovals(TransactionCase):
    def test_approval_centralization_toggle_and_access_defaults(self):
        company = self.env.company
        folder = self.env.ref("documents_approvals.document_approvals_folder")
        self.assertEqual(folder.access_internal, "none")
        self.assertEqual(folder.access_via_link, "none")
        self.assertEqual(company.approvals_folder_id, folder)

        requester = self.env["res.users"].create(
            {
                "name": "Approval Requester E2",
                "login": "app_req_e2",
                "email": "appreq.e2@example.test",
                "company_id": company.id,
                "company_ids": [Command.set([company.id])],
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        category = self.env["approval.category"].search([], limit=1) or self.env[
            "approval.category"
        ].create({"name": "Equipment E2"})
        req = self.env["approval.request"].create(
            {
                "name": "Camera Tripod Approval E2",
                "category_id": category.id,
                "request_owner_id": requester.id,
            }
        )
        att = self.env["ir.attachment"].create(
            {
                "name": "tripod_quote.pdf",
                "type": "binary",
                "raw": b"%PDF-1.4\n%%EOF\n",
                "mimetype": "application/pdf",
                "res_model": "approval.request",
                "res_id": req.id,
            }
        )
        doc = self.env["documents.document"].search([("attachment_id", "=", att.id)], limit=1)
        self.assertTrue(doc)
        self.assertEqual(doc.folder_id, folder)
        self.assertEqual((doc.access_internal, doc.access_via_link), ("none", "view"))
        self.assertEqual(doc.access_via_link, "view")
        self.assertFalse(doc.is_access_via_link_hidden)
        owner_grant = doc.access_ids.filtered(lambda a: a.partner_id == requester.partner_id)
        self.assertEqual(owner_grant.role, "view")
        self.assertEqual(req.action_get_attachment_view()["res_model"], "documents.document")

        # Duplicate with no_document must not spawn extra document
        att.copy()
        self.assertEqual(
            self.env["documents.document"].search_count(
                [("res_model", "=", "approval.request"), ("res_id", "=", req.id)]
            ),
            1,
        )

        # Unlinking attachment moves document to trash with unlinked backup copy
        att.unlink()
        self.assertFalse(doc.active)
        self.assertTrue(doc.attachment_id.exists())
        self.assertFalse(doc.attachment_id.res_model)

        # Toggle off & clear folder, then re-enable restores default folder
        company.write({"documents_approvals_settings": False, "approvals_folder_id": False})
        self.assertEqual(req.action_get_attachment_view()["res_model"], "ir.attachment")
        company.write({"documents_approvals_settings": True})
        self.assertEqual(company.approvals_folder_id, folder)
