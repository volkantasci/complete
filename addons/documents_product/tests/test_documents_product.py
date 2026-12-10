# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged

SPEC_PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


@tagged("post_install", "-at_install")
class TestDocumentsProduct(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.base_folder = cls.env.ref("documents.document_products_folder")
        cls.alias_folder = cls.env.ref("documents_product.document_product_folder")
        cls.sheet_tag = cls.env.ref("documents_product.documents_product_sheet_tag")

    def test_single_deduplicated_products_folder_and_default_disabled(self):
        self.assertEqual(self.base_folder.id, self.alias_folder.id)
        root_matches = self.env["documents.document"].search(
            [("type", "=", "folder"), ("folder_id", "=", False), ("name", "=", "Products")]
        )
        self.assertEqual(len(root_matches), 1)
        fresh_company = self.env["res.company"].create({"name": "Nordic Hardware Lab"})
        self.assertFalse(fresh_company.documents_product_settings)

    def test_product_and_variant_centralization_and_search(self):
        self.company.write(
            {
                "documents_product_settings": True,
                "product_folder_id": self.alias_folder.id,
                "product_tag_ids": [Command.set([self.sheet_tag.id])],
            }
        )
        template = self.env["product.template"].create({"name": "Thermal Valve V9"})
        variant = template.product_variant_id

        tmpl_att = self.env["ir.attachment"].create(
            {
                "name": "valve_v9_datasheet.pdf",
                "raw": SPEC_PDF,
                "mimetype": "application/pdf",
                "res_model": "product.template",
                "res_id": template.id,
            }
        )
        var_att = self.env["ir.attachment"].create(
            {
                "name": "valve_v9_brass_drawing.pdf",
                "raw": SPEC_PDF,
                "mimetype": "application/pdf",
                "res_model": "product.product",
                "res_id": variant.id,
            }
        )
        Doc = self.env["documents.document"]
        tmpl_doc = Doc.search([("attachment_id", "=", tmpl_att.id)])
        var_doc = Doc.search([("attachment_id", "=", var_att.id)])
        self.assertEqual(tmpl_doc.folder_id, self.alias_folder)
        self.assertIn(self.sheet_tag, tmpl_doc.tag_ids)
        self.assertEqual(tmpl_doc.product_template_id, template)
        self.assertEqual(var_doc.product_id, variant)
        self.assertEqual(var_doc.product_template_id, template)

        by_tmpl = Doc.search([("product_template_id", "=", template.id)])
        self.assertIn(tmpl_doc, by_tmpl)
        by_var = Doc.search([("product_id", "=", variant.id)])
        self.assertIn(var_doc, by_var)

        if "product.document" in self.env:
            prod_doc = (
                self.env["product.document"]
                .with_context(no_document=True)
                .create(
                    {
                        "name": "valve_v9_datasheet.pdf",
                        "ir_attachment_id": tmpl_att.id,
                        "res_model": "product.template",
                        "res_id": template.id,
                    }
                )
            )
            replacement = (
                self.env["ir.attachment"]
                .with_context(no_document=True)
                .create(
                    {
                        "name": "valve_v9_datasheet_rev2.pdf",
                        "raw": SPEC_PDF,
                        "mimetype": "application/pdf",
                    }
                )
            )
            tmpl_doc.write({"attachment_id": replacement.id})
            self.assertEqual(prod_doc.ir_attachment_id, replacement)

    def test_create_product_template_from_image_and_pdf(self):
        img_att = self.env["ir.attachment"].create(
            {
                "name": "ceramic_lamp.png",
                "raw": TINY_PNG,
                "mimetype": "image/png",
            }
        )
        pdf_att = self.env["ir.attachment"].create(
            {
                "name": "ceramic_lamp_manual.pdf",
                "raw": SPEC_PDF,
                "mimetype": "application/pdf",
            }
        )
        img_doc = self.env["documents.document"].create(
            {
                "name": "ceramic_lamp.png",
                "type": "binary",
                "attachment_id": img_att.id,
                "folder_id": self.alias_folder.id,
            }
        )
        pdf_doc = self.env["documents.document"].create(
            {
                "name": "ceramic_lamp_manual.pdf",
                "type": "binary",
                "attachment_id": pdf_att.id,
                "folder_id": self.alias_folder.id,
            }
        )
        action = (img_doc | pdf_doc).create_product_template()
        created = self.env["product.template"].browse(action["res_id"])
        self.assertEqual(created.name, "ceramic_lamp")
        self.assertTrue(bool(created.image_1920))
        self.assertEqual(pdf_doc.res_model, "product.template")
        self.assertEqual(pdf_doc.res_id, created.id)

        with self.assertRaises(UserError):
            self.alias_folder.create_product_template()

        self.company.write({"documents_product_settings": False})
        self.assertFalse(self.company.product_folder_id)
        self.company.write({"documents_product_settings": True})
        self.assertEqual(self.company.product_folder_id, self.alias_folder)
