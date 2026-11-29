# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The spreadsheet of each book (report_xlsx)."""

from odoo import models
from odoo.tools import format_date, formatLang


class CompleteTrBookXlsx(models.AbstractModel):
    _name = "report.complete_l10n_tr_books.report_book_xlsx"
    _inherit = "report.report_xlsx.abstract"
    _description = "Turkish Legal Book Spreadsheet"

    def get_workbook_options(self):
        # a label starting with "=" is text, never a formula
        options = super().get_workbook_options()
        options.update({"strings_to_formulas": False, "strings_to_urls": False})
        return options

    def _tr_formats(self, workbook, currency):
        money = self._report_xlsx_currency_format(currency)
        return {
            "title": workbook.add_format({"bold": True, "font_size": 14}),
            "head": workbook.add_format({"bold": True, "bg_color": "#DDDDDD", "border": 1}),
            "text": workbook.add_format({}),
            "bold": workbook.add_format({"bold": True}),
            "date": workbook.add_format({"num_format": "dd.mm.yyyy"}),
            "money": workbook.add_format({"num_format": money}),
            "money_bold": workbook.add_format({"num_format": money, "bold": True, "top": 1}),
        }

    def generate_xlsx_report(self, workbook, data, objects):
        wizard = self.env["complete.tr.book.wizard"].browse(
            (data or {}).get("wizard_id") or objects.ids
        )
        wizard.ensure_one()
        writer = {
            "journal": self._tr_write_journal,
            "ledger": self._tr_write_ledger,
            "trial": self._tr_write_trial,
        }[wizard.book]
        getter = {
            "journal": wizard._tr_journal_data,
            "ledger": wizard._tr_ledger_data,
            "trial": wizard._tr_trial_data,
        }[wizard.book]
        book = getter()
        sheet = workbook.add_worksheet(book["title"][:31])
        formats = self._tr_formats(workbook, book["currency"])
        row = self._tr_write_header(sheet, book, formats)
        writer(sheet, book, formats, row)

    def _tr_write_header(self, sheet, book, formats):
        _ = self.env._
        sheet.write_string(0, 0, book["title"], formats["title"])
        sheet.write_string(1, 0, book["company"], formats["bold"])
        if book["vat"]:
            sheet.write_string(1, 3, _("Tax ID: %(vat)s", vat=book["vat"]))
        if book.get("cumulative"):
            sheet.write_string(
                2,
                3,
                _("Cumulative totals from %(day)s", day=format_date(self.env, book["totals_from"])),
            )
        if book.get("brought_forward"):
            sheet.write_string(
                3,
                3,
                _(
                    "The totals include the balances brought forward from earlier years, which "
                    "are not in the journal: %(amount)s",
                    amount=formatLang(
                        self.env, book["brought_forward"], digits=book["currency"].decimal_places
                    ),
                ),
            )
        if book.get("level") == "both":
            sheet.write_string(
                4,
                3,
                _(
                    "Total: the sum of the accounts; the ledger account rows (in bold) are their "
                    "subtotals and are not added again."
                ),
            )
        if book.get("currency_notice"):
            sheet.write_string(1, 5, book["currency_notice"], formats["bold"])
        sheet.write_string(2, 0, _("Period"))
        sheet.write_datetime(2, 1, book["date_from"], formats["date"])
        sheet.write_datetime(2, 2, book["date_to"], formats["date"])
        sheet.write_string(3, 0, _("Fiscal Year"))
        sheet.write_datetime(3, 1, book["fiscal_year_from"], formats["date"])
        sheet.write_datetime(3, 2, book["fiscal_year_to"], formats["date"])
        return 5

    def _tr_heads(self, sheet, row, heads, widths, formats):
        for col, (head, width) in enumerate(zip(heads, widths, strict=True)):
            sheet.write_string(row, col, head, formats["head"])
            sheet.set_column(col, col, width)
        return row + 1

    def _tr_write_journal(self, sheet, book, formats, row):
        _ = self.env._
        heads = [
            _("Entry No."),
            _("Date"),
            _("Reference"),
            _("Account Code"),
            _("Account Name"),
            _("Description"),
            _("Debit"),
            _("Credit"),
        ]
        row = self._tr_heads(sheet, row, heads, [9, 11, 18, 12, 32, 36, 15, 15], formats)
        for entry in book["entries"]:
            for line in entry["lines"]:
                sheet.write_number(row, 0, entry["number"])
                sheet.write_datetime(row, 1, entry["date"], formats["date"])
                sheet.write_string(row, 2, entry["move"])
                sheet.write_string(row, 3, line["code"])
                sheet.write_string(row, 4, line["account"])
                sheet.write_string(row, 5, line["label"])
                sheet.write_number(row, 6, line["debit"], formats["money"])
                sheet.write_number(row, 7, line["credit"], formats["money"])
                row += 1
            sheet.write_number(row, 0, entry["number"], formats["bold"])
            sheet.write_string(row, 5, _("Entry total"), formats["bold"])
            sheet.write_number(row, 6, entry["debit"], formats["money_bold"])
            sheet.write_number(row, 7, entry["credit"], formats["money_bold"])
            row += 1
        sheet.write_string(row, 5, _("Total"), formats["bold"])
        sheet.write_number(row, 6, book["debit"], formats["money_bold"])
        sheet.write_number(row, 7, book["credit"], formats["money_bold"])

    def _tr_write_ledger(self, sheet, book, formats, row):
        _ = self.env._
        heads = [
            _("Date"),
            _("Entry No."),
            _("Reference"),
            _("Account Code"),
            _("Description"),
            _("Debit"),
            _("Credit"),
            _("Balance"),
        ]
        row = self._tr_heads(sheet, row, heads, [11, 9, 18, 12, 40, 15, 15, 15], formats)
        for account in book["accounts"]:
            sheet.write_string(row, 0, account["code"], formats["bold"])
            sheet.write_string(row, 2, account["name"], formats["bold"])
            row += 1
            sheet.write_string(row, 4, _("Opening balance"))
            sheet.write_number(row, 5, account["opening_debit"], formats["money"])
            sheet.write_number(row, 6, account["opening_credit"], formats["money"])
            sheet.write_number(row, 7, account["opening"], formats["money"])
            row += 1
            for line in account["rows"]:
                sheet.write_datetime(row, 0, line["date"], formats["date"])
                sheet.write_number(row, 1, line["number"])
                sheet.write_string(row, 2, line["move"])
                sheet.write_string(row, 3, line["code"])
                sheet.write_string(row, 4, line["label"])
                sheet.write_number(row, 5, line["debit"], formats["money"])
                sheet.write_number(row, 6, line["credit"], formats["money"])
                sheet.write_number(row, 7, line["balance"], formats["money"])
                row += 1
            sheet.write_string(row, 4, _("Account total"), formats["bold"])
            sheet.write_number(row, 5, account["debit"], formats["money_bold"])
            sheet.write_number(row, 6, account["credit"], formats["money_bold"])
            sheet.write_number(row, 7, account["balance"], formats["money_bold"])
            row += 2
        sheet.write_string(row, 4, _("Total"), formats["bold"])
        sheet.write_number(row, 5, book["debit"], formats["money_bold"])
        sheet.write_number(row, 6, book["credit"], formats["money_bold"])

    def _tr_write_trial(self, sheet, book, formats, row):
        _ = self.env._
        amounts = ["debit", "credit", "debit_balance", "credit_balance"]
        heads = [_("Account Code"), _("Account Name")]
        if book["with_opening"]:
            amounts = ["opening_debit", "opening_credit", *amounts]
            heads += [_("Opening Debit"), _("Opening Credit")]
        heads += [_("Debit"), _("Credit"), _("Debit Balance"), _("Credit Balance")]
        widths = [12, 40] + [16] * len(amounts)
        row = self._tr_heads(sheet, row, heads, widths, formats)
        for line in book["rows"]:
            text = formats["bold"] if line["level"] == 0 else formats["text"]
            money = formats["money_bold"] if line["level"] == 0 else formats["money"]
            sheet.write_string(row, 0, line["code"], text)
            sheet.write_string(row, 1, line["name"], text)
            for col, key in enumerate(amounts, start=2):
                sheet.write_number(row, col, line[key], money)
            row += 1
        sheet.write_string(row, 1, _("Total"), formats["bold"])
        for col, key in enumerate(amounts, start=2):
            sheet.write_number(row, col, book["totals"][key], formats["money_bold"])
