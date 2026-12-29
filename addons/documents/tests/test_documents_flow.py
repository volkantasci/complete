# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
# ruff: noqa: E501
import io
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import HttpCase, TransactionCase, tagged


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

@tagged("post_install", "-at_install")
class TestDocumentsUi(HttpCase):
    def test_pdf_card_thumbnail_generated_for_upload(self):
        """Issue #3: an uploaded PDF gets a real card thumbnail like the sample documents."""
        from reportlab.pdfgen import canvas as rl_canvas

        buf = io.BytesIO()
        canvas = rl_canvas.Canvas(buf)
        canvas.setFont("Helvetica", 14)
        canvas.drawString(72, 720, "Uploaded PDF thumbnail test")
        canvas.showPage()
        canvas.save()
        doc = (
            self.env["documents.document"]
            .with_context(documents_skip_audit=True)
            .create(
                {
                    "name": "uploaded_thumbnail_test.pdf",
                    "type": "binary",
                    "folder_id": self.env.ref("documents.document_inbox_folder").id,
                    "mimetype": "application/pdf",
                    "raw": buf.getvalue(),
                    "access_via_link": "view",
                }
            )
        )
        code = f"""
(async () => {{
    const waitFor = async (fn, label, ms = 40000) => {{
        const end = Date.now() + ms;
        while (Date.now() < end) {{
            const res = fn();
            if (res) return res;
            await new Promise((r) => setTimeout(r, 150));
        }}
        throw new Error("Timeout waiting for " + label);
    }};
    await waitFor(() => document.querySelector(".o_docs_workspace"), "documents workspace");
    const card = await waitFor(
        () => [...document.querySelectorAll(".o_docs_file_card")].find(
            (el) => (el.textContent || "").includes("uploaded_thumbnail_test.pdf")
        ),
        "uploaded document card"
    );
    const img = await waitFor(
        () => card.querySelector("img.o_docs_thumb_img"),
        "generated card thumbnail"
    );
    await waitFor(() => img.complete && img.naturalWidth > 0, "loaded card thumbnail");
    if (!img.getAttribute("src").includes("/documents/thumbnail/{doc.access_token}")) {{
        throw new Error("unexpected thumbnail URL: " + img.getAttribute("src"));
    }}
    const response = await fetch(img.src);
    if (response.status !== 200 || !(response.headers.get("content-type") || "").includes("image/png")) {{
        throw new Error("thumbnail endpoint: " + response.status + " " + response.headers.get("content-type"));
    }}
    console.log("test successful");
}})().catch((err) => console.error(err));
"""
        self.browser_js("/odoo/documents", code, login="admin", timeout=120)

    def test_arabic_filename_content_disposition(self):
        """Issue #3: a non-Latin document name must not crash the content endpoint."""
        raw = b"%PDF-1.4\n% test\n"
        doc = (
            self.env["documents.document"]
            .with_context(documents_skip_audit=True)
            .create(
                {
                    "name": "عقد إيجار 1.pdf",
                    "type": "binary",
                    "folder_id": self.env.ref("documents.document_inbox_folder").id,
                    "mimetype": "application/pdf",
                    "raw": raw,
                    "access_via_link": "view",
                }
            )
        )
        url = f"/documents/content/{doc.access_token}"
        # The Werkzeug test client mirrors the real WSGI header encoding: before the fix the
        # Arabic filename raised a latin-1 encoding error (the reported 500).
        response = self.url_open(url)
        self.assertEqual(response.status_code, 200)
        disposition = response.headers.get("Content-Disposition", "")
        self.assertIn("inline", disposition)
        self.assertIn("filename*=UTF-8''", disposition)
        self.assertIn("%D8%B9%D9%82%D8%AF", disposition)
        self.assertEqual(response.content, raw)

        download = self.url_open(url + "?download=1")
        self.assertEqual(download.status_code, 200)
        self.assertIn("attachment", download.headers.get("Content-Disposition", ""))
        self.assertIn("filename*=UTF-8''", download.headers.get("Content-Disposition", ""))
        self.assertEqual(download.content, raw)

    def test_debug_details_panel_props_validate(self):
        """Opening Documents with OWL prop validation must not crash the details panel."""
        code = """
(async () => {
    const waitFor = async (fn, label, ms = 20000) => {
        const end = Date.now() + ms;
        while (Date.now() < end) {
            const res = fn();
            if (res) return res;
            await new Promise((r) => setTimeout(r, 120));
        }
        throw new Error("Timeout waiting for " + label);
    };
    await waitFor(() => document.querySelector(".o_docs_workspace"), "documents workspace");
    await waitFor(() => document.querySelector(".o_docs_right_panel"), "documents details panel");
    await new Promise((r) => setTimeout(r, 1000));
    if (document.querySelector(".o_error_dialog")) {
        throw new Error("Documents opened an error dialog");
    }
    const text = document.body.textContent || "";
    if (text.includes("type is not a function") || text.includes("Invalid Props")) {
        throw new Error("Documents details panel props validation failed: " + text.slice(0, 300));
    }
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        self.browser_js("/odoo/documents", code, login="admin", timeout=120)
