# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The PDF of the books, made by the PDF engine. The engine fetches the report's style sheets
from the server, so the test is an HttpCase, which serves those requests while it runs."""

import io
from datetime import date

from odoo.tests import HttpCase, tagged
from odoo.tools.pdf import PdfFileReader

from .common import TrBooksDataCase


@tagged("post_install_l10n", "post_install", "-at_install")
class TestBookPdf(TrBooksDataCase, HttpCase):
    def render_pdf(self, report_name, wizard, data):
        report = self.env["ir.actions.report"]
        if report.get_pdf_engine_state(report._get_pdf_engine()) != "ok":
            self.skipTest("no PDF engine")
        # HttpCase lets the engine's requests through while it runs
        self.env.flush_all()
        return report.with_context(force_report_rendering=True)._render_qweb_pdf(
            report_name, wizard.ids, data=data
        )

    def test_pdf_render(self):
        for book in ("journal", "ledger", "trial"):
            wizard = self.wizard(book, lines_per_page=8)
            action = wizard.button_export_pdf()
            self.assertEqual(action["report_type"], "qweb-pdf")
            content, kind = self.render_pdf(action["report_name"], wizard, action["data"])
            self.assertEqual(kind, "pdf")
            self.assertTrue(content.startswith(b"%PDF"), book)

    def test_pdf_pages_follow_book_pages(self):
        """Each page of the book is one page of the PDF: the carried totals end each page."""
        for day in range(1, 25):
            self.entry(date(2025, 4, day), self.cash, self.sales, 10.0 * day, label=f"Sale {day}")
        for lines in (10, 45):
            wizard = self.wizard("journal", lines_per_page=lines)
            pages = len(wizard._tr_journal_data()["pages"])
            self.assertGreater(pages, 2)
            content, _kind = self.render_pdf(
                "complete_l10n_tr_books.report_journal_book", wizard, wizard._prepare_report_data()
            )
            self.assertEqual(len(PdfFileReader(io.BytesIO(content)).pages), pages, lines)
