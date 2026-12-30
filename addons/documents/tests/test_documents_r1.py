# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDocumentsR1Guards(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.inbox = cls.env.ref("documents.document_inbox_folder")
        cls.admin_folder = cls.env.ref("documents.document_admin_folder")
        cls.legal_folder = cls.env.ref("documents.document_legal_folder")
        cls.doc_user = cls.env["res.users"].create(
            {
                "name": "R1 Docs User",
                "login": "r1_docs_user",
                "email": "r1.docs@example.test",
                "group_ids": [Command.set([cls.env.ref("documents.group_documents_user").id])],
            }
        )
        cls.other_user = cls.env["res.users"].create(
            {
                "name": "R1 Other User",
                "login": "r1_other_user",
                "email": "r1.other@example.test",
                "group_ids": [Command.set([cls.env.ref("documents.group_documents_user").id])],
            }
        )

    def _make_doc(self, name="r1_doc.txt", folder=None, user=None, raw=b"hello", **extra):
        env = (user or self.env.user).env
        vals = {
            "name": name,
            "type": "binary",
            "folder_id": (folder or self.inbox).id,
            "raw": raw,
        }
        vals.update(extra)
        return env["documents.document"].with_context(documents_skip_audit=True).create(vals)

    def test_a1_copy_lands_in_my_drive_when_no_create_right(self):
        # The admin folder is view-only for regular users, so a copy of a doc in it
        # must land in the copier's own drive instead of the source folder.
        att = self.env["ir.attachment"].create(
            {"name": "source.pdf", "raw": b"%PDF-1.4\n", "mimetype": "application/pdf"}
        )
        doc = self.env["documents.document"].create(
            {
                "name": "source.pdf",
                "type": "binary",
                "folder_id": self.admin_folder.id,
                "access_internal": "view",
                "owner_id": self.env.ref("base.user_admin").id,
                "attachment_id": att.id,
            }
        )
        self.assertEqual(doc.with_user(self.doc_user).user_permission, "view")
        self.assertEqual(
            self.admin_folder.with_user(self.doc_user).user_permission, "view"
        )
        copied = doc.with_user(self.doc_user).copy()
        self.assertFalse(copied.folder_id)
        self.assertEqual(copied.owner_id, self.doc_user)
        self.assertEqual(copied.access_internal, "view")

    def test_a1_copy_explicit_folder_or_owner_raises(self):
        doc = self._make_doc("explicit.txt")
        with self.assertRaises(AccessError):
            doc.with_user(self.doc_user).copy({"folder_id": self.admin_folder.id})
        with self.assertRaises(AccessError):
            doc.with_user(self.doc_user).copy({"owner_id": self.other_user.id})

    def test_a1_copy_portal_refused(self):
        portal = self.env["res.users"].create(
            {
                "name": "R1 Portal",
                "login": "r1_portal_user",
                "email": "r1.portal@example.test",
                "group_ids": [Command.set([self.env.ref("base.group_portal").id])],
            }
        )
        doc = self._make_doc("portal_src.txt")
        with self.assertRaises(AccessError):
            doc.with_user(portal).copy()

    def test_a1_alias_on_copy_requires_manager(self):
        folder = self.env["documents.document"].create(
            {"name": "Alias Source Folder", "type": "folder", "folder_id": self.inbox.id}
        )
        with self.assertRaises(AccessError):
            folder.with_user(self.doc_user).copy({"alias_name": "alias-folder"})

    def test_a2_split_keeps_owner_for_folder_editor(self):
        from odoo.addons.documents.models.documents_document import _build_simple_pdf

        raw_pdf = _build_simple_pdf(["Split Test"], ["line"], page_count=2)
        owner = self.other_user
        doc = self._make_doc(
            "split_source.pdf",
            raw=raw_pdf,
            mimetype="application/pdf",
            owner_id=owner.id,
        )
        # doc_user is an editor through the Inbox folder's edit access.
        created = doc.with_user(self.doc_user)._pdf_split(
            [{"name": "split_a.pdf", "pages": [0]}, {"name": "split_b.pdf", "pages": [1]}]
        )
        self.assertEqual(len(created), 2)
        self.assertEqual(created.sudo().mapped("owner_id"), owner)

    def test_a2_trash_cleanup_keeps_protected_and_ancestors(self):
        if (
            "account.journal" not in self.env
            or "documents.account.folder.setting" not in self.env
        ):
            self.skipTest("accounting bridge not installed in this module subset")
        parent = self.env["documents.document"].create(
            {"name": "R2 Parent", "type": "folder", "folder_id": self.inbox.id}
        )
        protected = self.env["documents.document"].create(
            {"name": "R2 Protected", "type": "folder", "folder_id": parent.id}
        )
        child = self.env["documents.document"].create(
            {"name": "R2 Child", "type": "folder", "folder_id": protected.id}
        )
        # A journal sync setting marks the protected folder (accounting bridge).
        journal = self.env["account.journal"].search([], limit=1)
        self.assertTrue(journal)
        setting = self.env["documents.account.folder.setting"].search(
            [("journal_id", "=", journal.id)], limit=1
        )
        if not setting:
            self.skipTest("No accounting journal setting available in this module subset")
        old_folder = setting.folder_id
        setting.write({"folder_id": protected.id})
        try:
            old_dt = fields.Datetime.now().replace(year=2020)
            (parent | protected | child).with_context(active_test=False).write(
                {"active": False, "trashed_date": old_dt}
            )
            self.env["documents.document"]._gc_clear_bin()
            self.assertTrue(parent.exists())
            self.assertTrue(protected.exists())
            self.assertFalse(child.exists())
        finally:
            setting.write({"folder_id": old_folder.id})

    def test_a2_trash_write_keeps_explicit_trashed_date(self):
        # A caller-provided trashed_date must not be overwritten when trashing.
        doc = self._make_doc("r2_explicit_trash.txt")
        old_dt = fields.Datetime.now().replace(year=2020)
        doc.write({"active": False, "trashed_date": old_dt})
        self.assertEqual(doc.trashed_date, old_dt)
        doc.write({"active": True})
        self.assertFalse(doc.trashed_date)

    def test_a3_missing_linked_record_and_raw_write(self):
        partner = self.env["res.partner"].create({"name": "R1 Deleted Partner"})
        doc = self._make_doc("linked.txt", res_model="res.partner", res_id=partner.id)
        partner.unlink()
        doc.write({"raw": b"new content"})
        self.assertFalse(doc.res_model)
        self.assertFalse(doc.res_id)
        self.assertTrue(doc.attachment_id)

    def test_a3_empty_write_returns_true(self):
        result = self.env["documents.document"].write({"type": "folder"})
        self.assertTrue(result)

    def test_a3_request_upload_notifies_once(self):
        requester = self.other_user
        doc = self._make_doc(
            "requested.txt",
            type="request",
            owner_id=requester.id,
            requestee_partner_id=requester.partner_id.id,
        )
        before = len(
            doc.message_ids.filtered(
                lambda m: requester.partner_id in m.partner_ids
            )
        )
        doc.with_context(documents_skip_audit=True).replace_attachment("uploaded.txt", b"data")
        after = len(
            doc.message_ids.filtered(
                lambda m: requester.partner_id in m.partner_ids
            )
        )
        self.assertEqual(after - before, 1)

    def test_a3_move_posts_folder_messages(self):
        src = self.env["documents.document"].create(
            {"name": "R6 Src", "type": "folder", "folder_id": self.inbox.id}
        )
        dst = self.env["documents.document"].create(
            {"name": "R6 Dst", "type": "folder", "folder_id": self.inbox.id}
        )
        doc = self._make_doc("moved.txt", folder=src)
        before_src = len(src.message_ids)
        before_dst = len(dst.message_ids)
        doc.action_move_folder(dst.id, force=True)
        self.assertGreater(len(src.message_ids), before_src)
        self.assertGreater(len(dst.message_ids), before_dst)

    def test_a5_bridge_folder_binding_refused(self):
        if "documents_employee_folder_id" not in self.env.company._fields:
            self.skipTest("employee bridge not installed in this module subset")
        # The company employee folder (a bridge folder) cannot be bound to a record.
        company_root = self.env.company.documents_employee_folder_id
        self.assertTrue(company_root)
        project = self.env["project.project"].create({"name": "R5 Bridge Guard"})
        with self.assertRaises(ValidationError):
            project.write({"documents_folder_id": company_root.id})
        normal = self.env["documents.document"].create(
            {"name": "R5 Normal", "type": "folder", "folder_id": self.inbox.id}
        )
        project.write({"documents_folder_id": normal.id})
        self.assertEqual(project.documents_folder_id, normal)
