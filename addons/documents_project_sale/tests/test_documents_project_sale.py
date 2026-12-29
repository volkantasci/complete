# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests.common import TransactionCase, tagged

KICKOFF_PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


@tagged("post_install", "-at_install")
class TestDocumentsProjectSale(TransactionCase):
    def test_sale_order_generated_project_clones_template_folder_and_partner(self):
        partner = self.env["res.partner"].create({"name": "Marmara Logistics Group"})
        template_project = self.env["project.project"].create({"name": "Onboarding Blueprint"})
        blueprint_sub = self.env["documents.document"].create(
            {
                "name": "Kickoff Pack",
                "type": "folder",
                "folder_id": template_project.documents_folder_id.id,
            }
        )
        kickoff_att = (
            self.env["ir.attachment"]
            .with_context(no_document=True)
            .create(
                {
                    "name": "onboarding_checklist.pdf",
                    "raw": KICKOFF_PDF,
                    "mimetype": "application/pdf",
                    "res_model": "project.project",
                    "res_id": template_project.id,
                }
            )
        )
        self.env["documents.document"].with_context(no_document=True).create(
            {
                "name": "onboarding_checklist.pdf",
                "type": "binary",
                "attachment_id": kickoff_att.id,
                "folder_id": blueprint_sub.id,
                "res_model": "project.project",
                "res_id": template_project.id,
            }
        )

        service = self.env["product.product"].create(
            {
                "name": "Enterprise Onboarding Service",
                "type": "service",
                "service_tracking": "project_only",
                "project_template_id": template_project.id,
                "list_price": 4500.0,
            }
        )
        order = self.env["sale.order"].create(
            {
                "partner_id": partner.id,
                "order_line": [Command.create({"product_id": service.id, "product_uom_qty": 1.0})],
            }
        )
        created_project = order.order_line._timesheet_create_project()
        self.assertTrue(created_project)
        self.assertTrue(created_project.documents_folder_id)
        self.assertNotEqual(
            created_project.documents_folder_id, template_project.documents_folder_id
        )
        self.assertEqual(created_project.documents_folder_id.partner_id, partner)

        cloned_sub = self.env["documents.document"].search(
            [
                ("folder_id", "=", created_project.documents_folder_id.id),
                ("name", "=", "Kickoff Pack"),
                ("type", "=", "folder"),
            ]
        )
        self.assertEqual(len(cloned_sub), 1)
        cloned_doc = self.env["documents.document"].search(
            [("folder_id", "=", cloned_sub.id), ("name", "=", "onboarding_checklist.pdf")]
        )
        self.assertEqual(cloned_doc.res_id, created_project.id)
        self.assertEqual(cloned_doc.partner_id, partner)

    def test_r31_demo_data_confirms_sale_order_with_demo_helper(self):
        from pathlib import Path

        import odoo.addons.documents_project_sale as mod

        demo_file = Path(mod.__file__).parent / "demo/documents_project_sale_demo.xml"
        self.assertTrue(demo_file.is_file())
        content = demo_file.read_text(encoding="utf-8")
        self.assertIn('name="_action_confirm_demo"', content)
        self.assertNotIn('name="action_confirm"', content)
        self.assertIn("'send_email': False", content)
        self.assertIn("model=\"sale.order\"", content)
        # The demo order record exists in the demo data with a product line.
        self.assertIn('id="documents_project_sale_demo_order"', content)
        self.assertIn('id="documents_project_sale_demo_line"', content)
        self.assertIn('id="documents_project_sale_demo_product"', content)
