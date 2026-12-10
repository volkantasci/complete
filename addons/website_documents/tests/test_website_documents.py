# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWebsiteDocuments(TransactionCase):
    def test_domain_resolution_company_update_and_guard(self):
        company_a = self.env.company
        company_b = self.env["res.company"].create({"name": "Harbor Sub Co"})
        site_a = self.env["website"].search([("company_id", "=", company_a.id)], limit=1)
        site_b = self.env["website"].create(
            {
                "name": "Harbor Portal",
                "company_id": company_b.id,
                "domain": "https://harbor.example.test",
            }
        )
        folder = self.env["documents.document"].create(
            {"name": "Client Packet", "type": "folder", "company_id": company_a.id}
        )
        child = self.env["documents.document"].create(
            {
                "name": "Spec.txt",
                "type": "binary",
                "folder_id": folder.id,
                "company_id": company_a.id,
            }
        )
        if site_a:
            self.assertEqual(child.website_id, site_a)

        site_partner = self.env["website"].create(
            {
                "name": "Partner Portal",
                "company_id": company_a.id,
                "domain": "https://partners.example.test",
            }
        )
        child.write({"website_id": site_partner.id})
        self.assertTrue((child.access_url or "").startswith("https://partners.example.test"))

        restricted_user = self.env["res.users"].create(
            {
                "name": "Doc Clerk",
                "login": "doc_clerk_e1a",
                "email": "doc_clerk_e1a@example.test",
                "company_id": company_a.id,
                "company_ids": [(6, 0, [company_a.id])],
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("documents.group_documents_manager").id,
                        ],
                    )
                ],
            }
        )
        with self.assertRaises(AccessError):
            child.with_user(restricted_user).write({"website_id": site_b.id})

        folder._update_company(company_b.id)
        self.assertEqual(child.company_id, company_b)
        self.assertEqual(child.website_id, site_b)
