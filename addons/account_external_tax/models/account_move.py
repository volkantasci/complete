# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import fields, models


class AccountMove(models.Model):
    _name = "account.move"
    _inherit = ["account.move", "account.external.tax.mixin"]

    def _post(self, soft=True):
        self._commit_external_taxes()
        return super()._post(soft=soft)

    def unlink(self):
        self._void_external_taxes()
        return super().unlink()

    def _external_tax_is_downpayment(self):
        self.ensure_one()
        if "is_downpayment" not in self.env["account.move.line"]._fields:
            return False
        return any(self.invoice_line_ids.mapped("is_downpayment"))

    def _filtered_external_tax_moves(
        self,
    ):
        return self.filtered(
            lambda move: move.is_tax_computed_externally
            and move.state == "draft"
            and move.is_invoice(include_receipts=True)
            and not move._external_tax_is_downpayment()
        )

    def _get_lines_eligible_for_external_taxes(self):
        self.ensure_one()
        return self.invoice_line_ids.filtered(lambda line: line.display_type == "product")

    def _get_line_data_for_external_taxes(
        self,
    ):
        self.ensure_one()
        data = []
        for line in self._get_lines_eligible_for_external_taxes():
            data.append(
                {
                    "id": line.id,
                    "product_id": line.product_id.id,
                    "product_code": line.product_id.default_code or "",
                    "description": line.name or "",
                    "quantity": line.quantity,
                    "price_unit": line.price_unit,
                    "discount": line.discount,
                    "price_subtotal": line.price_subtotal,
                    "tax_ids": line.tax_ids.ids,
                    "product_uom_id": line.product_uom_id.id,
                    "display_type": line.display_type,
                }
            )
        return data

    def _get_date_for_external_taxes(self):
        self.ensure_one()
        return self.invoice_date or self.date or fields.Date.context_today(self)
