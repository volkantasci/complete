# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Vendor bill & customer invoice OCR digitization on account.move."""

from __future__ import annotations

import re
from typing import Any

from markupsafe import Markup, escape
from odoo import Command, _, models

INVOICE_OCR_MOVE_TYPES = frozenset({"in_invoice", "in_refund", "out_invoice", "out_refund"})
CURRENCY_ALIASES = {"TL": "TRY", "₺": "TRY", "$": "USD", "€": "EUR", "£": "GBP"}


def _clean_alnum(value: str | None) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", value or "").upper()


class AccountMove(models.Model):
    _name = "account.move"
    _inherit = ["account.move", "complete.ocr.mixin"]

    def _ocr_doc_type(self) -> str:
        return "invoice"

    def _ocr_can_digitize(self) -> bool:
        self.ensure_one()
        return self.state == "draft" and self.move_type in INVOICE_OCR_MOVE_TYPES

    def _ocr_match_partner(
        self,
        *,
        vat_raw: str | None = None,
        iban_raw: str | None = None,
        name_raw: str | None = None,
    ):
        """Resolve counterparty by Turkish VKN/TCKN, VAT, IBAN, or exact/fuzzy name."""
        self.ensure_one()
        Partner = self.env["res.partner"]
        own_partner_ids = {self.company_id.partner_id.id}
        company_domain = ["|", ("company_id", "=", False), ("company_id", "=", self.company_id.id)]

        # 1. VAT / VKN / TCKN match (handles 10/11-digit Turkish numbers with or without TR prefix)
        clean_vat = _clean_alnum(vat_raw)
        if clean_vat:
            candidates = {clean_vat}
            digits_only = re.sub(r"\D", "", clean_vat)
            if digits_only and len(digits_only) in (10, 11):
                candidates.add(digits_only)
                candidates.add(f"TR{digits_only}")
            if clean_vat.startswith("TR") and len(clean_vat) > 2:
                candidates.add(clean_vat[2:])
            matches = Partner.search(
                company_domain
                + [("vat", "in", sorted(candidates)), ("id", "not in", list(own_partner_ids))],
                limit=2,
            )
            if matches:
                return matches[0]

        # 2. Bank IBAN match
        clean_iban = _clean_alnum(iban_raw)
        if clean_iban and len(clean_iban) >= 12:
            bank = self.env["res.partner.bank"].search(
                [("sanitized_account_number", "=", clean_iban)],
                limit=1,
            )
            if bank and bank.partner_id and bank.partner_id.id not in own_partner_ids:
                return bank.partner_id

        # 3. Name match (exact case-insensitive, then substring)
        clean_name = (name_raw or "").strip()
        if clean_name:
            exact = Partner.search(
                company_domain
                + [("name", "=ilike", clean_name), ("id", "not in", list(own_partner_ids))],
                limit=1,
            )
            if exact:
                return exact
            if len(clean_name) >= 4:
                fuzzy = Partner.search(
                    company_domain
                    + [("name", "ilike", clean_name), ("id", "not in", list(own_partner_ids))],
                    limit=1,
                )
                if fuzzy:
                    return fuzzy

        # 4. Optional auto-creation when enabled on company
        if self.company_id.complete_ocr_create_partner and clean_name:
            vals: dict[str, Any] = {"name": clean_name, "company_id": self.company_id.id}
            return Partner.create(vals)
        return Partner

    def _ocr_match_currency(self, currency_code: str | None):
        code = (currency_code or "").strip().upper()
        if not code:
            return self.env["res.currency"]
        code = CURRENCY_ALIASES.get(code, code)
        return self.env["res.currency"].search(
            [("name", "=", code), ("active", "=", True)], limit=1
        )

    def _ocr_match_tax(self, rate: float, tax_use: str):
        self.ensure_one()
        taxes = self.env["account.tax"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("type_tax_use", "=", tax_use),
                ("amount_type", "=", "percent"),
                ("active", "=", True),
            ],
            order="sequence asc, id asc",
        )
        matching = [tax for tax in taxes if abs(tax.amount - rate) < 0.01]
        if matching:
            matching.sort(key=lambda t: (bool(t.price_include), t.sequence, t.id))
            return matching[0]
        return self.env["account.tax"]

    def _ocr_match_product(self, code: str | None, description: str | None):
        self.ensure_one()
        Product = self.env["product.product"]
        company_domain = ["|", ("company_id", "=", False), ("company_id", "=", self.company_id.id)]
        clean_code = (code or "").strip()
        if clean_code:
            match = Product.search(company_domain + [("default_code", "=", clean_code)], limit=1)
            if match:
                return match
        clean_desc = (description or "").strip()
        if clean_desc:
            match = Product.search(company_domain + [("name", "=ilike", clean_desc)], limit=1)
            if match:
                return match
        return Product

    def _ocr_apply_result(self, result: dict[str, Any], job=None) -> None:
        """Populate draft bill/invoice fields and lines from OCR extraction."""
        self.ensure_one()
        if not self._ocr_can_digitize():
            self.message_post(
                body=Markup("<p>%s</p>")
                % escape(_("OCR result received, but record is no longer a draft invoice/bill.")),
                subtype_xmlid="mail.mt_note",
            )
            return

        is_purchase = self.move_type in ("in_invoice", "in_refund")
        tax_use = "purchase" if is_purchase else "sale"
        extraction = result.get("extraction") if isinstance(result.get("extraction"), dict) else {}
        side_key = "supplier" if is_purchase else "client"
        side_dict = extraction.get(side_key) if isinstance(extraction.get(side_key), dict) else {}

        partner_name = side_dict.get("name") or self._ocr_selected(result, side_key)
        partner_vat = side_dict.get("vat") or self._ocr_selected(result, "VAT_Number")
        iban = self._ocr_selected(result, "iban")

        update_vals: dict[str, Any] = {}
        partner = self._ocr_match_partner(vat_raw=partner_vat, iban_raw=iban, name_raw=partner_name)
        if partner and not self.partner_id:
            update_vals["partner_id"] = partner.id

        currency = self._ocr_match_currency(self._ocr_selected(result, "currency"))
        if currency:
            update_vals["currency_id"] = currency.id

        inv_date = self._ocr_parse_date(self._ocr_selected(result, "date"))
        if inv_date:
            update_vals["invoice_date"] = inv_date

        due_date = self._ocr_parse_date(self._ocr_selected(result, "due_date"))
        if due_date:
            update_vals["invoice_date_due"] = due_date

        invoice_number = (self._ocr_selected(result, "invoice_id") or "").strip()
        if invoice_number and is_purchase and not self.ref:
            update_vals["ref"] = invoice_number

        payment_ref = (self._ocr_selected(result, "payment_ref") or "").strip()
        if payment_ref and not self.payment_reference:
            update_vals["payment_reference"] = payment_ref

        if update_vals:
            self.write(update_vals)

        # Build invoice lines if move does not already have manual lines
        raw_lines = result.get("invoice_lines") or []
        line_commands: list[Any] = []
        if isinstance(raw_lines, list) and raw_lines:
            for item in raw_lines:
                if not isinstance(item, dict):
                    continue
                desc = (item.get("description") or "").strip() or _("OCR Line")
                qty = self._ocr_parse_float(item.get("quantity"), 1.0) or 1.0
                unit_price = self._ocr_parse_float(item.get("unit_price"), 0.0)
                subtotal = self._ocr_parse_float(item.get("subtotal"), 0.0)
                if not unit_price and subtotal:
                    unit_price = subtotal / qty
                discount = self._ocr_parse_float(item.get("discount"), 0.0)

                tax_ids: list[int] = []
                raw_taxes = item.get("taxes") or []
                if isinstance(raw_taxes, (int, float, str)):
                    raw_taxes = [raw_taxes]
                for rate_val in raw_taxes:
                    rate = self._ocr_parse_float(rate_val, -1.0)
                    if rate >= 0.0:
                        tax = self._ocr_match_tax(rate, tax_use)
                        if tax:
                            tax_ids.append(tax.id)

                product = self._ocr_match_product(item.get("product_code"), desc)
                line_vals: dict[str, Any] = {
                    "name": desc,
                    "quantity": qty,
                    "price_unit": unit_price,
                    "discount": discount,
                }
                if product:
                    line_vals["product_id"] = product.id
                if tax_ids:
                    line_vals["tax_ids"] = [Command.set(tax_ids)]
                line_commands.append(Command.create(line_vals))
        else:
            fallback_subtotal = self._ocr_parse_float(self._ocr_selected(result, "subtotal"), 0.0)
            fallback_total = self._ocr_parse_float(self._ocr_selected(result, "total"), 0.0)
            amount = fallback_subtotal or fallback_total
            if amount:
                line_commands.append(
                    Command.create(
                        {
                            "name": invoice_number or _("OCR Digitized Document"),
                            "quantity": 1.0,
                            "price_unit": amount,
                        }
                    )
                )

        if line_commands and not self.invoice_line_ids:
            self.write({"invoice_line_ids": line_commands})

        extracted_total = self._ocr_parse_float(self._ocr_selected(result, "total"), 0.0)
        notes = [
            _("OCR digitization completed."),
            _("Counterparty detected: %s", partner_name or "-"),
            _("Document number: %s", invoice_number or "-"),
            _("Lines added: %s", len(line_commands)),
        ]
        if extracted_total and abs(self.amount_total - extracted_total) > 0.05:
            notes.append(
                _(
                    "Warning: OCR total (%(ocr).2f) differs from computed total (%(calc).2f). "
                    "Please verify tax rates and lines before posting.",
                    ocr=extracted_total,
                    calc=self.amount_total,
                )
            )
        body = Markup("<p>%s</p>") % Markup("<br/>").join(escape(line) for line in notes)
        self.message_post(body=body, subtype_xmlid="mail.mt_note")
