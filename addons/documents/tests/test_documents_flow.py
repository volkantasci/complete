# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
# ruff: noqa: E501
import base64
import io
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import HttpCase, TransactionCase, tagged

# Tiny 16x12 raster fixtures used by the image-thumbnail Chrome test.
IMG_PNG_B64 = "iVBORw0KGgoAAAANSUhEUgAAABAAAAAMCAIAAADkharWAAAAF0lEQVR4nGM8ISfHQApgIkn1qIYRpAEAccwBHAhqXtYAAAAASUVORK5CYII="
IMG_JPEG_B64 = "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAAMABADASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwDNooorxj4w/9k="
IMG_GIF_B64 = "R0lGODdhEAAMAIEAAMjIKAAAAAAAAAAAACwAAAAAEAAMAAAIGQABCBxIsKDBgwgTKlzIsKHDhxAjSpwoMCAAOw=="
IMG_WEBP_B64 = "UklGRjgAAABXRUJQVlA4ICwAAACQAQCdASoQAAwAAUAmJaACdLoAA5gA/vUnX/7aH/60P/1of9R39amRj59wAA=="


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

    def test_image_card_thumbnail_generated_for_upload(self):
        """Issue #3 follow-up: uploaded images get a real card thumbnail like PDFs."""
        Model = self.env["documents.document"].with_context(documents_skip_audit=True)
        inbox = self.env.ref("documents.document_inbox_folder")
        fixtures = [
            ("uploaded_thumbnail_test.png", "image/png", IMG_PNG_B64),
            ("uploaded_thumbnail_test.jpg", "image/jpeg", IMG_JPEG_B64),
            ("uploaded_thumbnail_test.gif", "image/gif", IMG_GIF_B64),
            ("uploaded_thumbnail_test.webp", "image/webp", IMG_WEBP_B64),
        ]
        docs = {}
        for name, mimetype, b64 in fixtures:
            docs[name] = Model.create(
                {
                    "name": name,
                    "type": "binary",
                    "folder_id": inbox.id,
                    "mimetype": mimetype,
                    "raw": base64.b64decode(b64),
                    "access_via_link": "view",
                }
            )
        # A stored thumbnail must be kept untouched; a broken image must keep the fallback tile;
        # an SVG is never canvas-rendered.
        stored = Model.create(
            {
                "name": "stored_thumbnail_test.png",
                "type": "binary",
                "folder_id": inbox.id,
                "mimetype": "image/png",
                "raw": base64.b64decode(IMG_PNG_B64),
                "thumbnail": IMG_PNG_B64,
                "access_via_link": "view",
            }
        )
        broken = Model.create(
            {
                "name": "broken_image_test.png",
                "type": "binary",
                "folder_id": inbox.id,
                "mimetype": "image/png",
                "raw": b"not a real image",
                "access_via_link": "view",
            }
        )
        svg = Model.create(
            {
                "name": "vector_test.svg",
                "type": "binary",
                "folder_id": inbox.id,
                "mimetype": "image/svg+xml",
                "raw": b'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="12"></svg>',
                "access_via_link": "view",
            }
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
    const findCard = (name) => [...document.querySelectorAll(".o_docs_file_card")].find(
        (card) => (card.querySelector(".o_docs_card_name")?.textContent || "").trim() === name
    );
    await waitFor(() => document.querySelector(".o_docs_workspace"), "documents workspace");
    const expected = [
        ["uploaded_thumbnail_test.png", "{docs["uploaded_thumbnail_test.png"].access_token}"],
        ["uploaded_thumbnail_test.jpg", "{docs["uploaded_thumbnail_test.jpg"].access_token}"],
        ["uploaded_thumbnail_test.gif", "{docs["uploaded_thumbnail_test.gif"].access_token}"],
        ["uploaded_thumbnail_test.webp", "{docs["uploaded_thumbnail_test.webp"].access_token}"],
    ];
    for (const [name, token] of expected) {{
        const card = await waitFor(() => findCard(name), "card " + name);
        const img = await waitFor(() => card.querySelector("img.o_docs_thumb_img"), "generated thumbnail " + name);
        if (!img.getAttribute("src").includes("/documents/thumbnail/" + token)) {{
            throw new Error(name + " unexpected thumbnail URL: " + img.getAttribute("src"));
        }}
        await waitFor(() => img.complete && img.naturalWidth > 0, "loaded thumbnail " + name);
        if (card.querySelector(".o_docs_filetype_tile")) {{
            throw new Error(name + " still shows the generic file-type tile");
        }}
    }}
    // Stored thumbnail is preserved, never regenerated through canvas.
    const storedCard = await waitFor(() => findCard("stored_thumbnail_test.png"), "stored card");
    const storedImg = await waitFor(() => storedCard.querySelector("img.o_docs_thumb_img"), "stored thumbnail");
    await waitFor(() => storedImg.complete && storedImg.naturalWidth > 0, "loaded stored thumbnail");
    // Broken image keeps the generic image tile and does not break the workspace.
    const brokenCard = await waitFor(() => findCard("broken_image_test.png"), "broken card");
    const brokenTile = await waitFor(() => brokenCard.querySelector(".o_docs_filetype_tile"), "broken fallback tile");
    if (brokenTile.getAttribute("data-extension") !== "png") {{
        throw new Error("broken image fallback tile extension: " + brokenTile.getAttribute("data-extension"));
    }}
    if (brokenTile.querySelector(".o_docs_filetype_icon")?.getAttribute("data-icon") !== "image") {{
        throw new Error("broken image fallback tile icon changed");
    }}
    const svgCard = await waitFor(() => findCard("vector_test.svg"), "SVG card");
    if (!svgCard.querySelector(".o_docs_filetype_tile")) {{
        throw new Error("SVG card must keep the generic file-type tile");
    }}
    if (svgCard.querySelector("img.o_docs_thumb_img")) {{
        throw new Error("SVG card must not get a generated thumbnail");
    }}
    if (!document.querySelector(".o_docs_workspace")) {{
        throw new Error("documents workspace disappeared");
    }}
    // Extension coverage of the client-side thumbnail queue helper.
    const thumbModule = odoo.loader.modules.get("@documents/views/documents_pdf_thumbnails");
    if (!thumbModule) {{
        throw new Error("documents thumbnail module is not loaded in the asset bundle");
    }}
    {{
        const shouldThumb = [
            ["photo.png", "png", ""], ["photo.jpg", "jpg", ""], ["photo.jpeg", "jpeg", ""],
            ["photo.gif", "gif", ""], ["photo.webp", "webp", ""], ["photo.bmp", "bmp", ""],
            ["photo.tiff", "tiff", ""], ["photo.tif", "tif", ""], ["doc.pdf", "pdf", ""],
            ["weird", "", "image/png"],
        ];
        for (const [name, ext, mime] of shouldThumb) {{
            const doc = {{ type: "binary", name, file_extension: ext, mimetype: mime }};
            if (!thumbModule.supportsThumbnailGeneration(doc)) {{
                throw new Error("expected thumbnail support for " + name + " / " + ext + " / " + mime);
            }}
        }}
        const shouldNotThumb = [
            ["vector.svg", "svg", "image/svg+xml"],
            ["vector2.svg", "svg", ""],
            ["notes.txt", "txt", "text/plain"],
            ["sheet.xlsx", "xlsx", ""],
            ["data.csv", "csv", "text/csv"],
            ["link", "", ""],
        ];
        for (const [name, ext, mime] of shouldNotThumb) {{
            const doc = {{ type: "binary", name, file_extension: ext, mimetype: mime }};
            if (thumbModule.supportsThumbnailGeneration(doc)) {{
                throw new Error("unexpected thumbnail support for " + name + " / " + ext + " / " + mime);
            }}
        }}
        if (thumbModule.supportsThumbnailGeneration({{ type: "url", name: "link.png", file_extension: "png" }})) {{
            throw new Error("URL documents must not get canvas thumbnails");
        }}
    }}
    console.log("test successful");
}})().catch((err) => console.error(err));
"""
        self.browser_js("/odoo/documents", code, login="admin", timeout=150)
        # Server side: the thumbnails were persisted through update_thumbnail; image cards keep
        # one; the broken image and SVG did not get one; the stored thumbnail was not overwritten.
        for doc in docs.values():
            doc.invalidate_recordset(["thumbnail", "thumbnail_status"])
            self.assertTrue(doc.thumbnail, f"{doc.name} thumbnail was not persisted")
            self.assertEqual(doc.thumbnail_status, "client_generated")
            thumbnail_raw = bytes(doc.thumbnail)
            self.assertTrue(thumbnail_raw.startswith(b"\x89PNG\r\n\x1a\n"), f"{doc.name} thumbnail is not PNG")
        stored.invalidate_recordset(["thumbnail", "thumbnail_status"])
        self.assertEqual(bytes(stored.thumbnail), base64.b64decode(IMG_PNG_B64))
        broken.invalidate_recordset(["thumbnail", "thumbnail_status"])
        self.assertFalse(broken.thumbnail)
        self.assertEqual(broken.thumbnail_status, "none")
        svg.invalidate_recordset(["thumbnail", "thumbnail_status"])
        self.assertFalse(svg.thumbnail)
        self.assertEqual(svg.thumbnail_status, "none")
