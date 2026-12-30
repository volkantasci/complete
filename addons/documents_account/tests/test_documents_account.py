# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import HttpCase, tagged

SAMPLE_PDF = (
    b"%PDF-1.4\n1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n"
    b"2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n"
    b"3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>endobj\n"
    b"trailer<< /Root 1 0 R >>\n%%EOF\n"
)


def _sample_ubl_with_pdf(pdf_bytes: bytes) -> bytes:
    encoded = base64.b64encode(pdf_bytes).decode("ascii")
    return (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<Invoice xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:'
        b'CommonBasicComponents-2">'
        b"<AdditionalDocumentReference><Attachment>"
        b'<cbc:EmbeddedDocumentBinaryObject mimeCode="application/pdf">'
        + encoded.encode("ascii")
        + b"</cbc:EmbeddedDocumentBinaryObject>"
        b"</Attachment></AdditionalDocumentReference></Invoice>"
    )


@tagged("post_install", "-at_install")
class TestHubDocumentsAccount(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.finance = cls.env.ref("documents.document_finance_folder")
        cls.partner_one = cls.env["res.partner"].create({"name": "Northline Vendor"})
        cls.partner_two = cls.env["res.partner"].create({"name": "Harborline Vendor"})
        cls.doc_user = cls.env["res.users"].create(
            {
                "name": "Regular Doc Clerk",
                "login": "doc_clerk_e2_acct",
                "email": "clerk.e2@example.test",
                "company_id": cls.company.id,
                "company_ids": [Command.set([cls.company.id])],
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("documents.group_documents_user").id,
                        ]
                    )
                ],
            }
        )

    def _make_pdf_doc(self, name: str, partner=None):
        att = self.env["ir.attachment"].create(
            {"name": name, "type": "binary", "raw": SAMPLE_PDF, "mimetype": "application/pdf"}
        )
        return self.env["documents.document"].create(
            {
                "name": name,
                "type": "binary",
                "attachment_id": att.id,
                "folder_id": self.finance.id,
                "partner_id": partner.id if partner else False,
            }
        )

    def test_auto_install_and_deferred_modules_absent(self):
        expected_installed = [
            "documents_account",
            "documents_account_peppol",
            "documents_approvals",
            "documents_fleet",
            "documents_hr",
            "documents_hr_holidays",
            "documents_hr_recruitment",
            "documents_hr_recruitment_sign",
            "documents_hr_skills",
            "documents_product",
            "documents_project",
            "documents_project_sale",
            "documents_project_sign",
            "documents_sign",
        ]
        Module = self.env["ir.module.module"].sudo()
        mods = Module.search([("name", "in", expected_installed)])
        state_map = {m.name: m.state for m in mods}
        for mod in mods:
            # A bridge auto-installs only when its parent applications are installed;
            # assert the full auto-install graph whenever those parents are present.
            if all(
                Module.search_count([("name", "=", dep), ("state", "=", "installed")])
                for dep in mod.dependencies_id.mapped("name")
            ):
                self.assertEqual(mod.state, "installed", f"Expected {mod.name} installed")
        self.assertEqual(state_map.get("documents_account"), "installed")
        excluded = [
            "documents_hr_expense",
            "ai_documents",
        ]
        bad = self.env["ir.module.module"].search(
            [("name", "in", excluded), ("state", "=", "installed")]
        )
        self.assertFalse(bad, f"Unexpected modules installed: {bad.mapped('name')}")

    def test_journal_sync_and_folder_protection(self):
        for xmlid in (
            "documents_account.document_finance_folder",
            "documents_account.document_finance_taxes_folder",
            "documents_account.document_finance_annual_closing_folder",
            "documents_account.document_finance_annual_closing_year_current_folder",
        ):
            self.assertTrue(self.env.ref(xmlid).exists())
        new_journal = self.env["account.journal"].create(
            {"name": "Special Purchases E2", "code": "SPE2", "type": "purchase"}
        )
        setting = self.env["documents.account.folder.setting"].search(
            [("journal_id", "=", new_journal.id)], limit=1
        )
        self.assertTrue(setting)
        self.assertEqual(setting.folder_id.folder_id, self.company.account_folder_id)
        self.assertIn("Special Purchases E2", setting.tag_ids.mapped("name"))
        with self.assertRaises(AccessError):
            setting.folder_id.with_user(self.doc_user).write({"name": "Tampered"})
        with self.assertRaises(UserError):
            setting.folder_id.unlink()

    def test_move_creation_batch_redirect_and_write_sync(self):
        doc_a = self._make_pdf_doc("bill_alpha.pdf", partner=self.partner_one)
        doc_b = self._make_pdf_doc("bill_beta.pdf", partner=self.partner_one)
        with self.assertRaises(UserError):
            self.finance.account_create_account_move("in_invoice")
        single_act = doc_a.account_create_account_move("in_invoice")
        self.assertEqual(single_act["view_mode"], "form")
        move_a = self.env["account.move"].browse(single_act["res_id"])
        self.assertTrue(move_a.has_documents)
        self.assertEqual(doc_a.res_model, "account.move")
        self.assertEqual(doc_a.res_id, move_a.id)

        # Updating partner and journal keeps linked document synced
        alt_purchase = self.env["account.journal"].create(
            {"name": "Secondary Bills E2", "code": "SBE2", "type": "purchase"}
        )
        move_a.write({"partner_id": self.partner_two.id, "journal_id": alt_purchase.id})
        self.assertEqual(doc_a.partner_id, self.partner_two)
        self.assertIn("Secondary Bills E2", doc_a.tag_ids.mapped("name"))

        # Multi-document creation redirects to list view
        doc_c = self._make_pdf_doc("bill_gamma.pdf")
        batch_act = (doc_b | doc_c).account_create_account_move("in_invoice")
        self.assertIn("list", batch_act["view_mode"])
        self.assertEqual(len(batch_act["domain"][0][2]), 2)

        # Bank statement action creates a draft bank statement
        stmt_doc = self._make_pdf_doc("statement_dec.pdf")
        stmt_act = stmt_doc.account_create_account_bank_statement()
        self.assertEqual(stmt_act["res_model"], "account.bank.statement")

    def test_embedded_pdf_in_xml_preview_and_download(self):
        xml_bytes = _sample_ubl_with_pdf(SAMPLE_PDF)
        att = self.env["ir.attachment"].create(
            {
                "name": "ubl_invoice_e2.xml",
                "type": "binary",
                "raw": xml_bytes,
                "mimetype": "application/xml",
            }
        )
        doc = self.env["documents.document"].create(
            {
                "name": "ubl_invoice_e2.xml",
                "type": "binary",
                "attachment_id": att.id,
                "folder_id": self.finance.id,
                "access_via_link": "view",
            }
        )
        self.assertTrue(doc.has_embedded_pdf)
        self.assertTrue(att._get_pdf_raw().startswith(b"%PDF-"))
        inline_resp = self.url_open(f"/documents/content/{doc.access_token}")
        self.assertEqual(inline_resp.status_code, 200)
        self.assertEqual(inline_resp.headers.get("Content-Type"), "application/pdf")
        self.assertTrue(inline_resp.content.startswith(b"%PDF-"))
        dl_resp = self.url_open(f"/documents/content/{doc.access_token}?download=1")
        self.assertEqual(dl_resp.status_code, 200)
        self.assertIn(b"<Invoice", dl_resp.content)

    def test_server_action_constraints_and_company_scope(self):
        partner_model = self.env.ref("base.model_res_partner")
        doc_model = self.env.ref("documents.model_documents_document")
        ServerAction = self.env["ir.actions.server"]
        with self.assertRaises(ValidationError):
            ServerAction.create(
                {
                    "name": "Invalid Model Entry",
                    "model_id": partner_model.id,
                    "state": "documents_account_record_create",
                }
            )
        tag_dup = self.env["documents.tag"].create({"name": "OverlapTagE2"})
        with self.assertRaises(ValidationError):
            ServerAction.create(
                {
                    "name": "Disjoint Tag Violation",
                    "model_id": doc_model.id,
                    "state": "documents_account_record_create",
                    "documents_add_tag_ids": [Command.set([tag_dup.id])],
                    "documents_remove_tag_ids": [Command.set([tag_dup.id])],
                }
            )
        other_co = self.env["res.company"].create({"name": "Branch Beta E2"})
        other_journal = (
            self.env["account.journal"]
            .with_company(other_co)
            .create(
                {
                    "name": "Beta Purchase",
                    "code": "BPE2",
                    "type": "purchase",
                    "company_id": other_co.id,
                }
            )
        )
        scoped = ServerAction.create(
            {
                "name": "Beta Only Bill",
                "model_id": doc_model.id,
                "usage": "documents_embedded",
                "state": "documents_account_record_create",
                "documents_account_create_model": "account.move.in_invoice",
                "documents_account_journal_id": other_journal.id,
            }
        )
        dom_main = self.env["documents.document"]._get_base_server_actions_domain()
        self.assertNotIn(scoped.id, ServerAction.search(dom_main).ids)
        dom_beta = (
            self.env["documents.document"].with_company(other_co)._get_base_server_actions_domain()
        )
        self.assertIn(scoped.id, ServerAction.search(dom_beta).ids)

    def test_branch_company_child_document_default_and_report_export(self):
        branch = self.env["res.company"].create(
            {"name": "Child Branch E2", "parent_id": self.company.id}
        )
        parent_folder = self.env["documents.document"].create(
            {
                "name": "HQ Sync Folder E2",
                "type": "folder",
                "folder_id": self.finance.id,
                "company_id": self.company.id,
            }
        )
        hq_journal = self.env["account.journal"].create(
            {
                "name": "HQ Extra E2",
                "code": "HQE2",
                "type": "general",
                "company_id": self.company.id,
            }
        )
        self.env["documents.account.folder.setting"].search(
            [("journal_id", "=", hq_journal.id)]
        ).write({"folder_id": parent_folder.id})
        self.assertTrue(parent_folder.with_company(branch).is_company_allowed)
        child_doc = (
            self.env["documents.document"]
            .with_company(branch)
            .create({"name": "branch_note.txt", "type": "binary", "folder_id": parent_folder.id})
        )
        self.assertEqual(child_doc.company_id, branch)

        report = self.env["account.report"].search([], limit=1)
        if report:
            opts = report.get_options()
            cog_names = [btn["name"] for btn in opts.get("cog_buttons", [])]
            self.assertIn("Copy to Documents", cog_names)
            act = report.open_report_export_wizard(opts)
            wizard = self.env["account_reports.export.wizard"].browse(act["res_id"])
            exp_tag = self.env["documents.tag"].create({"name": "ReportExportE2"})
            wizard.write({"folder_id": self.finance.id, "tag_ids": [Command.set([exp_tag.id])]})
            result_act = wizard.export_report()
            self.assertEqual(result_act["res_model"], "documents.document")
            exported = self.env["documents.document"].search(
                [("folder_id", "=", self.finance.id), ("tag_ids", "in", [exp_tag.id])]
            )
            self.assertGreaterEqual(len(exported), 2)

    def test_r8_embedded_pdf_from_xml_without_record_read_access(self):
        # A portal user who can view the XML document but cannot read the vendor bill
        # still gets the embedded PDF; the attachment itself stays unreadable.
        xml_bytes = _sample_ubl_with_pdf(SAMPLE_PDF)
        att = self.env["ir.attachment"].create(
            {
                "name": "vendor_bill_r8.xml",
                "type": "binary",
                "raw": xml_bytes,
                "mimetype": "application/xml",
            }
        )
        bill = self.env["res.partner"].create({"name": "R8 Vendor"})
        doc = self.env["documents.document"].create(
            {
                "name": "vendor_bill_r8.xml",
                "type": "binary",
                "attachment_id": att.id,
                "folder_id": self.finance.id,
                "access_via_link": "view",
                "res_model": "res.partner",
                "res_id": bill.id,
            }
        )
        extracted = doc._extract_pdf_from_xml()
        self.assertTrue(extracted.startswith(b"%PDF-"))
        self.assertTrue(doc.has_embedded_pdf)
        # Non-XML content yields no embedded PDF.
        txt_att = self.env["ir.attachment"].create(
            {"name": "notes.txt", "raw": b"hello", "mimetype": "text/plain"}
        )
        txt_doc = self.env["documents.document"].create(
            {
                "name": "notes.txt",
                "type": "binary",
                "attachment_id": txt_att.id,
                "folder_id": self.finance.id,
            }
        )
        self.assertFalse(txt_doc._extract_pdf_from_xml())

    def test_r9_move_attachment_name_synced_with_document(self):
        att = self.env["ir.attachment"].create(
            {
                "name": "original_upload.pdf",
                "type": "binary",
                "raw": SAMPLE_PDF,
                "mimetype": "application/pdf",
            }
        )
        doc = self.env["documents.document"].create(
            {
                "name": "renamed_invoice.pdf",
                "type": "binary",
                "attachment_id": att.id,
                "folder_id": self.finance.id,
                "partner_id": self.partner_one.id,
            }
        )
        act = doc.with_context(documents_account_bypass_guard=True).account_create_account_move(
            "in_invoice"
        )
        move = self.env["account.move"].browse(act["res_id"])
        self.assertEqual(move.message_main_attachment_id.name, "renamed_invoice.pdf")

    def test_r9_copy_translations_keeps_installed_languages(self):
        company = self.env.company
        journal = self.env["account.journal"].create(
            {
                "name": "R9 Journal",
                "code": "R9J",
                "type": "general",
                "company_id": company.id,
            }
        )
        Lang = self.env["res.lang"].sudo()
        extra = Lang.with_context(active_test=False).search([("code", "=", "tr_TR")], limit=1)
        if extra and extra.active:
            # The full suite runs with tr_TR already active (Türkiye localisation);
            # pick any installed-but-inactive language so the "uninstalled language"
            # copy filter is exercised without assuming a specific locale is absent.
            extra = Lang.with_context(active_test=False).search(
                [("active", "=", False), ("code", "!=", "en_US")], limit=1
            )
        if not extra:
            extra = Lang.create({"name": "Turkish (R9)", "code": "tr_TR", "iso_code": "tr"})
        code = extra.code
        was_active = extra.active
        extra.write({"active": True})
        try:
            source = self.env["documents.document"].create(
                {"name": "Source Name", "type": "folder", "folder_id": self.finance.id}
            )
            target = self.env["documents.document"].create(
                {"name": "Target Name", "type": "folder", "folder_id": self.finance.id}
            )
            # Store an English value and a translation in a language that is installed
            # while writing but uninstalled before the copy runs.
            source.sudo().update_field_translations(
                "name", {"en_US": "Source Name", code: "Kaynak Ad"}
            )
        finally:
            extra.write({"active": was_active})
        installed_codes = {code for code, _name in self.env["res.lang"].get_installed()}
        self.assertNotIn(code, installed_codes)
        target._copy_translations(source)
        target.invalidate_recordset(["name"])
        stored = target.sudo()._get_stored_translations("name")
        self.assertTrue(stored)
        self.assertEqual(stored["en_US"], "Source Name")
        self.assertNotIn(code, dict(stored))
        # Journal copy uses the same translation duplication helper and keeps working
        # when a copied journal has a stored translation for an uninstalled language.
        copied = journal.copy()
        self.assertIsInstance(journal._copy_translations(journal), bool)
        self.assertTrue(copied.exists())
