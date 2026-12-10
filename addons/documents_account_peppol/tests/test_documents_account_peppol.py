# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHubDocumentsAccountPeppol(TransactionCase):
    def test_peppol_reception_mode_settings_and_offline_routing(self):
        company = self.env.company
        finance = self.env.ref("documents.document_finance_folder")
        tag = self.env["documents.tag"].create({"name": "PeppolIncomingE2"})
        settings = self.env["res.config.settings"].create(
            {
                "company_id": company.id,
                "peppol_reception_mode": "documents",
                "documents_account_peppol_folder_id": finance.id,
                "documents_account_peppol_tag_ids": [Command.set([tag.id])],
            }
        )
        settings._onchange_peppol_reception_mode()
        self.assertFalse(settings.peppol_purchase_journal_required)
        settings.execute()
        self.assertEqual(company.peppol_reception_mode, "documents")
        self.assertEqual(company.documents_account_peppol_folder_id, finance)

        priv_key = self.env["certificate.key"]._generate_rsa_private_key(company)
        proxy_types = self.env["account_edi_proxy_client.user"]._get_peppol_proxy_types()
        proxy_user = self.env["account_edi_proxy_client.user"].create(
            {
                "id_client": "demo-peppol-e2-001",
                "company_id": company.id,
                "private_key_id": priv_key.id,
                "proxy_type": proxy_types[0] if proxy_types else "peppol",
                "edi_mode": "demo",
                "edi_identification": "0208:0477472701",
                "refresh_token": "offline-token-e2",
            }
        )
        att = self.env["ir.attachment"].create(
            {
                "name": "peppol_bill_001.xml",
                "type": "binary",
                "raw": b"<Invoice><ID>INV-PEP-1</ID></Invoice>",
                "mimetype": "application/xml",
            }
        )
        before_moves = self.env["account.move"].search_count([])
        outcome = proxy_user._peppol_import_invoice(att, "done", "uuid-peppol-e2-999")
        self.assertEqual(outcome, {"uuid": "uuid-peppol-e2-999"})
        self.assertEqual(self.env["account.move"].search_count([]), before_moves)
        doc = self.env["documents.document"].search([("attachment_id", "=", att.id)], limit=1)
        self.assertTrue(doc)
        self.assertEqual(doc.folder_id, finance)
        self.assertIn(tag, doc.tag_ids)
        notes = " ".join(doc.message_ids.mapped("body"))
        self.assertIn("uuid-peppol-e2-999", notes)
        view_arch = self.env["res.config.settings"].get_view(
            view_id=self.env.ref("account_peppol.res_config_settings_view_form").id,
            view_type="form",
        )["arch"]
        self.assertIn('name="peppol_reception_mode"', view_arch)
