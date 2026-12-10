# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged

AGREEMENT_PDF = (
    b"%PDF-1.4\n"
    b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R/Resources<<>>>>endobj\n"
    b"xref\n0 4\n"
    b"0000000000 65535 f \n"
    b"0000000009 00000 n \n"
    b"0000000052 00000 n \n"
    b"0000000101 00000 n \n"
    b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n178\n%%EOF\n"
)


@tagged("post_install", "-at_install")
class TestDocumentsSign(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sign_folder = cls.env.ref("documents_sign.document_sign_folder")
        cls.sign_action = cls.env.ref(
            "documents_sign.ir_actions_server_create_sign_template_direct"
        )
        cls.inbox = cls.env.ref("documents.document_inbox_folder")
        cls.signer = cls.env["res.partner"].create(
            {"name": "Deniz Yilmaz", "email": "deniz.yilmaz@example.test"}
        )

    def test_root_folder_guards_pins_and_gc_domain(self):
        with self.assertRaises(UserError):
            self.sign_folder.write({"active": False})
        with self.assertRaises(UserError):
            self.sign_folder.unlink()
        with self.assertRaises(ValidationError):
            self.sign_folder.write({"company_id": self.env.company.id})

        expected_roots = (
            ("documents", "document_admin_folder"),
            ("documents", "document_inbox_folder"),
            ("documents_sign", "document_sign_folder"),
            ("documents", "document_legal_folder"),
            ("documents", "document_finance_folder"),
        )
        for mod_name, rec_name in expected_roots:
            xmlid = f"{mod_name}.{rec_name}"
            folder = self.env.ref(xmlid, raise_if_not_found=False)
            if folder:
                self.assertIn(self.sign_action, folder.pinned_action_ids, msg=xmlid)

        gc_dom = self.env["documents.document"]._get_gc_clear_bin_domain()
        self.assertIn(("res_model", "not in", ["sign.request", "sign.document"]), gc_dom)

    def test_create_sign_template_from_pdf_and_import_wizard(self):
        tag = self.env["documents.tag"].create({"name": "NDA Ready", "color": 3})
        pdf_att = self.env["ir.attachment"].create(
            {
                "name": "mutual_nda.pdf",
                "raw": AGREEMENT_PDF,
                "mimetype": "application/pdf",
            }
        )
        pdf_doc = self.env["documents.document"].create(
            {
                "name": "mutual_nda.pdf",
                "type": "binary",
                "attachment_id": pdf_att.id,
                "folder_id": self.inbox.id,
                "tag_ids": [Command.set([tag.id])],
            }
        )
        action = pdf_doc.document_sign_create_sign_template()
        self.assertEqual(action.get("tag"), "sign.Template")
        template = self.env["sign.template"].browse(action["context"]["id"])
        self.assertEqual(template.folder_id, self.inbox)
        self.assertIn(tag, template.documents_tag_ids)

        role = self.env["sign.item.role"].search([], limit=1) or self.env["sign.item.role"].create(
            {"name": "Counterparty"}
        )
        request = self.env["sign.request"].create(
            {
                "template_id": template.id,
                "reference": "Mutual NDA 2026",
                "request_item_ids": [
                    Command.create(
                        {
                            "partner_id": self.signer.id,
                            "role_id": role.id,
                            "signer_email": self.signer.email,
                        }
                    )
                ],
            }
        )
        self.assertEqual(request.reference_doc, pdf_doc)
        link_action = request._get_linked_record_action()
        self.assertEqual(link_action.get("type"), "ir.actions.act_url")
        self.assertIn(pdf_doc.access_token, link_action.get("url", ""))

        wizard = self.env["sign.import.documents"].create({"selected_document": pdf_doc.id})
        imp_action = wizard.action_import_and_create()
        imp_template = self.env["sign.template"].browse(imp_action["context"]["id"])
        self.assertEqual(imp_template.folder_id, self.sign_folder)

        txt_att = self.env["ir.attachment"].create(
            {
                "name": "notes.txt",
                "raw": b"plain text content",
                "mimetype": "text/plain",
            }
        )
        txt_doc = self.env["documents.document"].create(
            {
                "name": "notes.txt",
                "type": "binary",
                "attachment_id": txt_att.id,
                "folder_id": self.inbox.id,
            }
        )
        with self.assertRaises(UserError):
            txt_doc.document_sign_create_sign_template()
        with self.assertRaises(UserError):
            self.sign_folder.document_sign_create_sign_template()

    def test_completed_documents_archived_without_duplication_and_preserve_edit(self):
        pdf_att = self.env["ir.attachment"].create(
            {
                "name": "vendor_sla.pdf",
                "raw": AGREEMENT_PDF,
                "mimetype": "application/pdf",
            }
        )
        template = self.env["sign.template"].create(
            {
                "name": "Vendor SLA Template",
                "folder_id": self.sign_folder.id,
            }
        )
        self.env["sign.document"].create(
            {
                "template_id": template.id,
                "attachment_id": pdf_att.id,
                "sequence": 1,
            }
        )
        role = self.env["sign.item.role"].search([], limit=1)
        if not role:
            role = self.env["sign.item.role"].create({"name": "Counterparty"})
        request = self.env["sign.request"].create(
            {
                "template_id": template.id,
                "reference": "Vendor SLA 2026",
                "request_item_ids": [
                    Command.create(
                        {
                            "partner_id": self.signer.id,
                            "role_id": role.id,
                            "signer_email": self.signer.email,
                        }
                    )
                ],
            }
        )
        generated = request._generate_completed_documents()
        self.assertTrue(generated)
        Doc = self.env["documents.document"]
        archived = Doc.search(
            [
                ("res_model", "=", "sign.request"),
                ("res_id", "=", request.id),
                ("type", "!=", "folder"),
            ]
        )
        self.assertEqual(len(archived), len(generated))
        self.assertTrue(all(d.folder_id == self.sign_folder for d in archived))

        first_doc = archived[:1]
        signer_grant = first_doc.access_ids.filtered(lambda g: g.partner_id == self.signer)
        self.assertEqual(signer_grant.role, "view")

        signer_grant.write({"role": "edit"})
        from odoo.addons.documents_sign.models.sign_models import _grant_completed_sign_access

        _grant_completed_sign_access(request)
        signer_grant.invalidate_recordset(["role"])
        self.assertEqual(signer_grant.role, "edit")
