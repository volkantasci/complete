# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re

from odoo.exceptions import UserError
from odoo.tests import HttpCase, tagged

from .common import FollowupCommon


@tagged("post_install", "-at_install")
class TestMutabakat(FollowupCommon):

    def _report_text(self, partners):
        html = (
            self.env["ir.actions.report"]
            .sudo()
            ._render_qweb_html(
                "complete_account_followup.mutabakat_report", partners.ids
            )[0]
            .decode()
        )
        text = re.sub(r"<[^>]+>", " ", html)
        return " ".join(text.split())

    def test_01_tr_mutabakat_html(self):
        self.company.country_id = self.env.ref("base.tr")
        self._invoice(self.partner, amount=250, due_days_ago=10)
        report = self.env.ref("complete_account_followup.mutabakat_report")
        self.assertEqual(
            report.report_name, "complete_account_followup.mutabakat_report_document"
        )
        text = self._report_text(self.partner)
        self.assertIn("Cari Hesap Mutabakat Formu", text)
        self.assertIn("30 gün", text)
        self.assertIn("Türk Ticaret Kanunu", text)
        self.assertIn("Follow-up Customer", text)
        self.assertIn("Follow-up Customer", text)
        self.assertEqual(report.name, "Cari Hesap Mutabakat Formu")
        self.assertEqual(
            self.env["ir.actions.report"]._get_report_from_name(
                "complete_account_followup.mutabakat_report_document"
            ),
            report,
        )
        self.assertIn("mutabakat", report.report_name)
        self.assertEqual(report.model, "res.partner")
        self.assertEqual(report.report_type, "qweb-pdf")

    def test_02_tr_mutabakat_wizard_attachment(self):
        self.company.country_id = self.env.ref("base.tr")
        invoice = self._invoice(self.partner, amount=100, due_days_ago=10)
        wiz = self.env["complete.followup.reminder.wizard"].create(
            {
                "partner_ids": [(6, 0, self.partner.ids)],
                "invoice_ids": [(6, 0, invoice.ids)],
                "include_mutabakat": True,
            }
        )
        wiz.action_send()
        att = self.env["ir.attachment"].search(
            [("name", "=", "Cari Hesap Mutabakat Formu.pdf")], limit=1
        )
        self.assertTrue(att)
        # In test mode without a PDF engine the rendering falls back to HTML, so
        # assert the attachment has content and the form title.
        self.assertTrue(att.raw.content)
        text = re.sub(r"<[^>]+>", " ", att.raw.content.decode(errors="ignore"))
        self.assertIn("Cari Hesap Mutabakat Formu", " ".join(text.split()))

    def test_03_non_tr_company_mutabakat_refused(self):
        self.company.country_id = self.env.ref("base.us")
        invoice = self._invoice(self.partner, amount=100, due_days_ago=10)
        wiz = self.env["complete.followup.reminder.wizard"].create(
            {
                "partner_ids": [(6, 0, self.partner.ids)],
                "invoice_ids": [(6, 0, invoice.ids)],
                "include_mutabakat": True,
            }
        )
        with self.assertRaises(UserError):
            wiz.action_send()

    def test_04_invoice_reminder_html(self):
        invoice = self._invoice(self.partner, amount=90, due_days_ago=10)
        html = (
            self.env["ir.actions.report"]
            ._render_qweb_html(
                "complete_account_followup.invoice_reminder_report",
                invoice.ids,
                data={"body": "<p>Please pay the overdue invoice.</p>"},
            )[0]
            .decode()
        )
        text = " ".join(re.sub(r"<[^>]+>", " ", html).split())
        self.assertIn("Payment Reminder", text)
        self.assertIn("Please pay the overdue invoice.", text)

    def test_05_letter_channel_creates_attachment(self):
        invoice = self._invoice(self.partner, amount=90, due_days_ago=10)
        wiz = self.env["complete.followup.reminder.wizard"].create(
            {
                "partner_ids": [(6, 0, self.partner.ids)],
                "invoice_ids": [(6, 0, invoice.ids)],
                "channel": "letter",
            }
        )
        action = wiz.action_send()
        self.assertEqual(action["type"], "ir.actions.act_url")
        attachments = self.env["ir.attachment"].search(
            [("name", "like", "Reminder-%")], limit=1
        )
        self.assertTrue(attachments)
        self.assertTrue(attachments.raw.content)


@tagged("post_install", "-at_install")
class TestMutabakatPdf(FollowupCommon, HttpCase):
    """Real PDF generation through the wkhtmltopdf engine, as in the books module."""

    def _render_pdf(self, report_name, docids, data=None):
        report = self.env["ir.actions.report"]
        if report.get_pdf_engine_state(report._get_pdf_engine()) != "ok":
            self.skipTest("no PDF engine")
        self.env.flush_all()
        return report.with_context(force_report_rendering=True)._render_qweb_pdf(
            report_name, docids, data=data
        )

    def test_01_mutabakat_pdf(self):
        self.company.country_id = self.env.ref("base.tr")
        self._invoice(self.partner, amount=250, due_days_ago=10)
        content, kind = self._render_pdf(
            "complete_account_followup.mutabakat_report", self.partner.ids
        )
        self.assertEqual(kind, "pdf")
        self.assertTrue(content.startswith(b"%PDF"))

    def test_02_invoice_reminder_pdf(self):
        invoice = self._invoice(self.partner, amount=90, due_days_ago=10)
        content, kind = self._render_pdf(
            "complete_account_followup.invoice_reminder_report",
            invoice.ids,
            data={"body": "<p>Please pay the overdue invoice.</p>"},
        )
        self.assertEqual(kind, "pdf")
        self.assertTrue(content.startswith(b"%PDF"))
