# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import fields, models


class AccountJournal(models.Model):
    _inherit = "account.journal"

    qif_decimal_point = fields.Char(
        string="QIF Decimal Separator",
        default=".",
        help="Character used as the decimal separator in QIF statement files.",
    )
    qif_date_format = fields.Selection(
        selection=[
            ("month_first", "mm/dd/yy"),
            ("day_first", "dd/mm/yy"),
        ],
        string="QIF Dates format",
        default="day_first",
        help="Order in which the day and month appear in QIF statement dates.",
    )

    def _get_bank_statements_available_import_formats(self):
        formats = super()._get_bank_statements_available_import_formats()
        formats.append("QIF")
        return formats
