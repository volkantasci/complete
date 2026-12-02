# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDocumentsFlow(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.inbox = cls.env.ref("documents.document_inbox_folder")
        cls.finance = cls.env.ref("documents.document_finance_folder")
        cls.admin_folder = cls.env.ref("documents.document_admin_folder")
        cls.partner = cls.env["res.partner"].create(
            {"name": "Northwind Logistics", "email": "docs@northwind.example"}
        )
        cls.doc_user = cls.env["res.users"].create(
            {
                "name": "Dana Documents",
                "login": "dana_docs_user",
                "email": "dana@example.com",
                "group_ids": [(6, 0, [cls.env.ref("documents.group_documents_user").id])],
            }
        )
        cls.other_user = cls.env["res.users"].create(
            {
                "name": "Owen Other",
                "login": "owen_docs_other",
                "email": "owen@example.com",
                "group_ids": [(6, 0, [cls.env.ref("documents.group_documents_user").id])],
            }
        )

    def test_01_request_file_versioning_and_lock(self):
        """A8: Request creates placeholder + activity; replacing versions; lock blocks others."""
        wiz = (
            self.env["documents.request_wizard"]
            .with_user(self.doc_user)
            .create(
                {
                    "name": "Q4 Compliance Certificate",
                    "requestee_id": self.partner.id,
                    "folder_id": self.inbox.id,
                    "activity_date_deadline_range": 10,
                    "activity_date_deadline_range_type": "days",
                }
            )
        )
        req_doc = wiz.request_document()
        self.assertEqual(req_doc.type, "request")
        self.assertEqual(req_doc.folder_id, self.inbox)
        self.assertTrue(req_doc.request_activity_id)

        # Fulfill request with v1 binary, then upload v2 and verify version history
        att1 = req_doc.with_user(self.doc_user).replace_attachment(
            "q4_cert_v1.pdf", b"%PDF-1.4 v1", mimetype="application/pdf"
        )
        self.assertEqual(req_doc.type, "binary")
        self.assertEqual(req_doc.attachment_id, att1)

        att2 = req_doc.with_user(self.doc_user).replace_attachment(
            "q4_cert_v2.pdf", b"%PDF-1.4 v2", mimetype="application/pdf"
        )
        self.assertEqual(req_doc.attachment_id, att2)
        self.assertIn(att1, req_doc.previous_attachment_ids)

        # Lock document as doc_user; other non-admin user must be blocked from writing
        req_doc.with_user(self.doc_user).toggle_lock()
        self.assertEqual(req_doc.lock_uid, self.doc_user)
        with self.assertRaises(AccessError):
            req_doc.with_user(self.other_user).write({"name": "Tampered.pdf"})

        # Unlock by locking user succeeds
        req_doc.with_user(self.doc_user).toggle_lock()
        self.assertFalse(req_doc.lock_uid)

    def test_02_move_acl_confirmation_shortcut_and_pinned_action(self):
        """A8/R9/R11: Moving across differing ACL folders warns; shortcuts & pinned action work."""
        att = self.env["ir.attachment"].create(
            {
                "name": "lease.pdf",
                "type": "binary",
                "raw": b"%PDF-1.4 sample",
                "mimetype": "application/pdf",
            }
        )
        doc = self.env["documents.document"].create(
            {
                "name": "lease.pdf",
                "type": "binary",
                "folder_id": self.inbox.id,
                "attachment_id": att.id,
                "access_internal": "edit",
                "access_via_link": "none",
            }
        )
        # Admin folder has access_internal='view' != 'edit' -> must prompt confirmation
        move_res = doc.action_move_folder(self.admin_folder.id, force=False)
        self.assertTrue(move_res["needs_confirmation"])
        self.assertEqual(doc.folder_id, self.inbox)

        # Force move updates folder & inherits destination access
        confirmed = doc.action_move_folder(self.admin_folder.id, force=True)
        self.assertFalse(confirmed["needs_confirmation"])
        self.assertEqual(doc.folder_id, self.admin_folder)
        self.assertEqual(doc.access_internal, "view")

        # Shortcut points to target without duplicating attachment
        shortcut = doc.action_create_shortcut(self.inbox.id)
        self.assertEqual(shortcut.shortcut_document_id, doc)
        self.assertEqual(shortcut.attachment_id, doc.attachment_id)

        # Execute pinned 'Send to Finance' server action on shortcut in Inbox
        send_fin = self.env.ref("documents.ir_actions_server_send_to_finance")
        shortcut.action_execute_embedded_action(send_fin.id)
        self.assertEqual(shortcut.folder_id, self.finance)

    def test_03_trash_restore_purge_and_sharing_audit(self):
        """A8/A10/R10: Trash archives, restores, purges after delay; sharing & workspace RPC."""
        doc = self.env["documents.document"].create(
            {
                "name": "quarterly_notes.txt",
                "type": "binary",
                "folder_id": self.inbox.id,
                "raw": b"Quarterly review summary",
            }
        )
        # Share with contact and flush tracking cron
        doc.action_update_access_rights(
            access_internal="view",
            access_via_link="view",
            partners={self.partner.id: "view"},
        )
        self.assertEqual(doc.access_via_link, "view")
        self.assertTrue(doc.access_ids.filtered(lambda a: a.partner_id == self.partner))
        self.env["documents.access.tracking"]._cron_flush_access_logs()

        # Archive to Trash & restore
        doc.action_archive()
        self.assertFalse(doc.active)
        self.assertTrue(doc.trashed_date)
        doc.action_unarchive()
        self.assertTrue(doc.active)

        # Trash and backdate beyond 30-day retention -> _gc_clear_bin purges it
        doc.action_archive()
        doc.with_context(active_test=False).write(
            {"trashed_date": fields.Datetime.now() - timedelta(days=45)}
        )
        purged = self.env["documents.document"]._gc_clear_bin()
        self.assertGreaterEqual(purged, 1)
        self.assertFalse(doc.exists())

        # Workspace batch RPC returns structured Drive roots and Inbox data
        payload = self.env["documents.document"].get_workspace_data(folder_key=self.inbox.id)
        self.assertEqual(payload["folder_key"], self.inbox.id)
        self.assertTrue(any(f["name"] == "Inbox" for f in payload["folder_tree"]))

    def test_04_tag_pinned_action_guard(self):
        """Tags referenced by pinned Server Actions cannot be deleted."""
        tag = self.env["documents.tag"].create({"name": "Protected Tag", "color": 3})
        self.env["ir.actions.server"].create(
            {
                "name": "Tag Action Guard Test",
                "model_id": self.env.ref("documents.model_documents_document").id,
                "usage": "documents_embedded",
                "state": "code",
                "code": f"# reference tag {tag.id} Protected Tag",
            }
        )
        with self.assertRaises(UserError):
            tag.unlink()
