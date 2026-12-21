# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, fields, models
from odoo.fields import Domain


class ProductUnspscCode(models.Model):
    _name = "product.unspsc.code"
    _description = "UNSPSC Code"
    _order = "code"
    _rec_names_search = ("name", "code")

    code = fields.Char(required=True, index=True)
    name = fields.Char(required=True, translate=True)
    applies_to = fields.Selection(
        selection=[
            ("product", "Product"),
            ("uom", "Unit of Measure"),
        ],
        required=True,
        default="product",
    )
    active = fields.Boolean(default=True)

    @api.depends("code", "name")
    def _compute_display_name(self):
        for record in self:
            record.display_name = f"{record.code} {record.name or ''}"

    @api.model
    def _search_display_name(self, operator, value):
        if operator in Domain.NEGATIVE_OPERATORS:
            return NotImplemented
        if operator == "in" and isinstance(value, (list, tuple)):
            codes = [item.split(" ")[0] for item in value if isinstance(item, str)]
            return ["|", ("code", "in", codes), ("name", "in", list(value))]
        if isinstance(value, str):
            name = value or ""
            code_prefix = name.split(" ")[0]
            if operator in ("ilike", "like", "=ilike", "=like"):
                code_operator = "=ilike" if operator in ("ilike", "=ilike") else "=like"
                return [
                    "|",
                    ("code", code_operator, code_prefix + "%"),
                    ("name", operator, name),
                ]
            return ["|", ("code", operator, name), ("name", operator, name)]
        return super()._search_display_name(operator, value)
