# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from markupsafe import Markup, escape
from odoo import Command, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.float_utils import float_compare

HANDOVER_MODES = [
    ("pickup", "Pickup"),
    ("return", "Return"),
]


class RentalOrderHandoverWizard(models.TransientModel):
    _name = "rental.order.wizard"
    _description = "Rental Pickup and Return Handover Wizard"

    order_id = fields.Many2one(
        comodel_name="sale.order",
        string="Order",
        required=True,
        ondelete="cascade",
    )
    rental_wizard_line_ids = fields.One2many(
        comodel_name="rental.order.wizard.line",
        inverse_name="rental_order_wizard_id",
        string="Items",
    )
    status = fields.Selection(
        selection=HANDOVER_MODES,
        string="Operation",
        default="pickup",
        required=True,
    )
    is_late = fields.Boolean(
        related="order_id.is_late",
        string="Overdue",
    )

    @api.model
    def _default_wizard_line_vals(self, order_lines, mode: str) -> list[dict]:
        rows = []
        for sol in order_lines:
            remaining_pick = max(0.0, sol.product_uom_qty - sol.qty_delivered)
            remaining_ret = max(0.0, sol.qty_delivered - sol.qty_returned)
            rows.append(
                {
                    "order_line_id": sol.id,
                    "product_id": sol.product_id.id,
                    "qty_reserved": sol.product_uom_qty,
                    "qty_delivered": remaining_pick if mode == "pickup" else sol.qty_delivered,
                    "qty_returned": remaining_ret if mode == "return" else sol.qty_returned,
                }
            )
        return rows

    @api.model
    def default_get(self, fields_list) -> dict:
        defaults = super().default_get(fields_list)
        if "rental_wizard_line_ids" not in fields_list:
            return defaults
        line_ids = self.env.context.get("order_line_ids") or []
        if not line_ids:
            return defaults
        mode = defaults.get("status") or self.env.context.get("default_status") or "pickup"
        order_lines = self.env["sale.order.line"].browse(line_ids)
        defaults["rental_wizard_line_ids"] = [
            Command.create(vals) for vals in self._default_wizard_line_vals(order_lines, mode)
        ]
        return defaults

    @api.onchange("order_id", "status")
    def _get_wizard_lines(self) -> None:
        if not self.order_id:
            self.rental_wizard_line_ids = [Command.clear()]
            return
        line_ids = self.env.context.get("order_line_ids") or []
        if line_ids:
            order_lines = self.env["sale.order.line"].browse(line_ids)
        else:
            precision = self.env["decimal.precision"].precision_get("Product Unit")
            candidates = self.order_id._active_handover_lines()
            if self.status == "return":
                order_lines = candidates.filtered(
                    lambda s: float_compare(
                        s.qty_delivered, s.qty_returned, precision_digits=precision
                    )
                    > 0
                )
            else:
                order_lines = candidates.filtered(
                    lambda s: float_compare(
                        s.product_uom_qty, s.qty_delivered, precision_digits=precision
                    )
                    > 0
                )
        self.rental_wizard_line_ids = [Command.clear()] + [
            Command.create(vals)
            for vals in self._default_wizard_line_vals(order_lines, self.status)
        ]

    def apply(self) -> bool:
        self.ensure_one()
        bullets = self.rental_wizard_line_ids._apply()
        if bullets:
            heading = self.env._("Return:") if self.status == "return" else self.env._("Pickup:")
            items_html = Markup("").join(Markup("<li>%s</li>") % entry for entry in bullets)
            self.order_id.message_post(
                body=Markup("<b>%s</b><ul>%s</ul>") % (escape(heading), items_html),
                subtype_xmlid="mail.mt_note",
            )
        return True


class RentalOrderHandoverWizardLine(models.TransientModel):
    _name = "rental.order.wizard.line"
    _description = "Rental Pickup and Return Handover Line"

    rental_order_wizard_id = fields.Many2one(
        comodel_name="rental.order.wizard",
        string="Handover Wizard",
        required=True,
        ondelete="cascade",
    )
    order_line_id = fields.Many2one(
        comodel_name="sale.order.line",
        string="Order Line",
        required=True,
        ondelete="cascade",
    )
    product_id = fields.Many2one(
        comodel_name="product.product",
        string="Product",
        required=True,
        ondelete="cascade",
    )
    status = fields.Selection(
        related="rental_order_wizard_id.status",
        string="Operation",
    )
    qty_reserved = fields.Float(
        string="Reserved",
        digits="Product Unit",
    )
    qty_delivered = fields.Float(
        string="Picked-up",
        digits="Product Unit",
    )
    qty_returned = fields.Float(
        string="Returned",
        digits="Product Unit",
    )

    @api.constrains("qty_returned", "qty_delivered")
    def _only_pickedup_can_be_returned(self) -> None:
        precision = self.env["decimal.precision"].precision_get("Product Unit")
        for row in self:
            if row.status != "return":
                continue
            projected = row.order_line_id.qty_returned + row.qty_returned
            if (
                float_compare(
                    projected, row.order_line_id.qty_delivered, precision_digits=precision
                )
                > 0
            ):
                raise ValidationError(
                    self.env._(
                        "Cannot return more units of '%(item)s' than were picked up.",
                        item=row.product_id.display_name,
                    )
                )

    def _apply(self) -> list[str]:
        precision = self.env["decimal.precision"].precision_get("Product Unit")
        notes = []
        for row in self:
            sol = row.order_line_id
            uom_label = sol.product_uom_id.name or ""
            if row.status == "pickup":
                delta = row.qty_delivered
                if float_compare(delta, 0.0, precision_digits=precision) <= 0:
                    continue
                if float_compare(delta, 0.0, precision_digits=precision) > 0:
                    sol.qty_delivered += delta
                    notes.append(f"{row.product_id.display_name}: {delta} {uom_label}".strip())
            else:
                row._only_pickedup_can_be_returned()
                delta = row.qty_returned
                if float_compare(delta, 0.0, precision_digits=precision) <= 0:
                    continue
                sol.qty_returned += delta
                notes.append(f"{row.product_id.display_name}: {delta} {uom_label}".strip())
        return notes
