# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Company-level OCR digitization preferences for accounting documents."""

from __future__ import annotations

from odoo import fields, models

OCR_MODE_SELECTION = [
    ("no_send", "Do not digitize"),
    ("manual_send", "Digitize on demand only"),
    ("auto_send", "Digitize automatically on upload"),
]


class ResCompany(models.Model):
    _inherit = "res.company"

    complete_ocr_in_invoice_mode = fields.Selection(
        selection=OCR_MODE_SELECTION,
        string="Vendor Bills OCR Mode",
        default="manual_send",
        required=True,
    )
    complete_ocr_out_invoice_mode = fields.Selection(
        selection=OCR_MODE_SELECTION,
        string="Customer Invoices OCR Mode",
        default="manual_send",
        required=True,
    )
    complete_ocr_create_partner = fields.Boolean(
        string="Create Unknown Partners on OCR",
        default=False,
        help="Automatically create a new partner when OCR finds an unmatched vendor or customer.",
    )
