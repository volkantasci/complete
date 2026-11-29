# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""GİB e-Defter document type and payment method fields on account.move."""

from __future__ import annotations

from odoo import fields, models

EDEFTER_DOCUMENT_TYPES = [
    ("invoice", "Fatura (invoice)"),
    ("check", "Çek (check)"),
    ("voucher", "Makbuz / Fiş (voucher)"),
    ("shipment", "İrsaliye (shipment)"),
    ("order-customer", "Müşteri Siparişi (order-customer)"),
    ("order-vendor", "Satıcı Siparişi (order-vendor)"),
    ("other", "Diğer (other)"),
]


class AccountMove(models.Model):
    _inherit = "account.move"

    tr_edefter_doc_type = fields.Selection(
        selection=EDEFTER_DOCUMENT_TYPES,
        string="e-Defter Document Type",
        help=(
            "GİB XBRL-GL gl-cor:documentType override. Left blank, customer/vendor invoices "
            "automatically map to 'invoice'."
        ),
    )
    tr_edefter_doc_type_desc = fields.Char(
        string="e-Defter Document Type Description",
        help="Required by GİB Schematron when e-Defter Document Type is 'other'.",
    )
    tr_edefter_doc_number = fields.Char(
        string="e-Defter Document Number",
        help="External document number written to gl-cor:documentNumber (defaults to ref/name).",
    )
    tr_edefter_doc_date = fields.Date(
        string="e-Defter Document Date",
        help="External document date written to gl-cor:documentDate (defaults to invoice date).",
    )
    tr_edefter_payment_method = fields.Char(
        string="e-Defter Payment Method",
        help=(
            "Payment method label written to gl-bus:paymentMethod (e.g. 'Nakit', 'Banka', 'Çek'). "
            "Inferred from cash/bank journals when left empty."
        ),
    )

    def _tr_edefter_resolve_document_info(self):
        """Return (doc_type, doc_type_desc, doc_number, doc_date, payment_method) for this move."""
        self.ensure_one()
        doc_type = self.tr_edefter_doc_type or False
        doc_type_desc = (self.tr_edefter_doc_type_desc or "").strip()
        doc_number = (self.tr_edefter_doc_number or "").strip()
        doc_date = self.tr_edefter_doc_date or False

        if not doc_type and self.move_type in (
            "out_invoice",
            "out_refund",
            "in_invoice",
            "in_refund",
        ):
            doc_type = "invoice"

        if doc_type:
            if not doc_number:
                doc_number = (self.ref or self.name or "").strip()
            if not doc_date:
                doc_date = self.invoice_date or self.date
            if doc_type == "other" and not doc_type_desc:
                doc_type_desc = (self.journal_id.name or "Diğer Belge").strip()

        payment_method = (self.tr_edefter_payment_method or "").strip()
        if not payment_method and self.journal_id:
            if self.journal_id.type == "cash":
                payment_method = "Nakit"
            elif self.journal_id.type == "bank":
                payment_method = "Banka"

        return doc_type, doc_type_desc, doc_number, doc_date, payment_method
