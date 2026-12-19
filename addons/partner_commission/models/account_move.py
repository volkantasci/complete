# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from dateutil.relativedelta import relativedelta
from odoo import _, api, fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    referrer_id = fields.Many2one(comodel_name="res.partner",
        string="Referrer",
        domain=[("grade_id", "!=", False)],
        tracking=True,
    )
    commission_po_line_id = fields.Many2one(
        comodel_name="purchase.order.line",
        string="Commission Purchase Order Line",
        copy=False,
    )

    def _get_commission_sale_order(self):
        self.ensure_one()
        for line in self.invoice_line_ids:
            if line.sale_line_ids:
                return line.sale_line_ids[:1].order_id
            subscription = getattr(line, "subscription_id", False)
            if subscription:
                return subscription
        if self.invoice_origin:
            origin_name = self.invoice_origin.split(",")[0].strip()
            order = (
                self.env["sale.order"]
                .sudo()
                .search([("name", "=", origin_name)], limit=1)
            )
            if order:
                return order
        return self.env["sale.order"]

    def _get_sale_order_for_invoice_line(self, line):
        self.ensure_one()
        if line.sale_line_ids:
            return line.sale_line_ids[:1].order_id
        subscription = getattr(line, "subscription_id", False)
        if subscription:
            return subscription
        return self._get_commission_sale_order()

    def _get_sales_representative(self) -> models.BaseModel:
        self.ensure_one()
        if self.invoice_user_id:
            return self.invoice_user_id
        sale_order = self._get_commission_sale_order()
        if sale_order.user_id:
            return sale_order.user_id
        return self.env.user

    def _get_commission_purchase_order_domain(self) -> list:
        self.ensure_one()
        commission_company_id = self.company_id.id
        return [
            ("partner_id", "=", self.referrer_id.id),
            ("company_id", "=", commission_company_id),
            ("currency_id", "=", self.currency_id.id),
            ("purchase_type", "=", "commission"),
            ("state", "=", "draft"),
        ]

    def _get_commission_purchase_order(self) -> models.BaseModel:
        self.ensure_one()
        PurchaseOrder = self.env["purchase.order"].sudo()
        purchase_order = PurchaseOrder.search(
            self._get_commission_purchase_order_domain(), limit=1
        )
        representative = self._get_sales_representative()
        if not purchase_order:
            purchase_order = PurchaseOrder.create(
                {
                    "partner_id": self.referrer_id.id,
                    "company_id": self.company_id.id,
                    "currency_id": self.currency_id.id,
                    "purchase_type": "commission",
                    "user_id": representative.id,
                }
            )
        elif not purchase_order.user_id and representative:
            purchase_order.write({"user_id": representative.id})
        if representative and representative.partner_id:
            purchase_order.message_subscribe(partner_ids=representative.partner_id.ids)
        return purchase_order.sudo(False)

    @api.model
    def _commission_deferred_months(self, start_date, end_date):
        if not start_date or not end_date or end_date <= start_date:
            return 0
        delta = relativedelta(end_date, start_date)
        months = delta.years * 12 + delta.months
        if delta.days > 0:
            months += 1
        return months

    def _get_commission_description(self, rule_details):
        self.ensure_one()
        chunks = [
            _(
                "Invoice %s - %s - untaxed %s %s",
                self.name,
                self.partner_id.display_name,
                self.amount_untaxed,
                self.currency_id.display_name,
            )
        ]
        for line, rule, _amount in rule_details:
            segments = [
                _(
                    "%s: base %s, rate %s%%",
                    line.product_id.display_name or line.name,
                    line.price_subtotal,
                    rule.rate,
                )
            ]
            order = self._get_sale_order_for_invoice_line(line)
            if order:
                segments.append(_("order %s", order.name))
                if order.is_subscription and order.start_date and order.end_date:
                    segments.append(
                        _("subscription %s to %s", order.start_date, order.end_date)
                    )
            deferred_start = getattr(line, "deferred_start_date", False)
            deferred_end = getattr(line, "deferred_end_date", False)
            if deferred_start and deferred_end:
                months = self._commission_deferred_months(deferred_start, deferred_end)
                segments.append(
                    _(
                        "deferred %s to %s (%s months)",
                        deferred_start,
                        deferred_end,
                        months,
                    )
                )
            chunks.append("; ".join(segments))
        return "\n".join(chunks)

    def _make_invoice_commission(self):
        self.ensure_one()
        if not self.referrer_id or self.commission_po_line_id:
            return self.env["purchase.order.line"]
        rule_totals = {}
        rule_details = []
        for line in self.invoice_line_ids.filtered(
            lambda line: line.display_type == "product"
        ):
            matched_rule = line._get_commission_rule()
            if not matched_rule:
                continue
            amount = self.currency_id.round(
                line.price_subtotal * matched_rule.rate / 100.0
            )
            if matched_rule.id not in rule_totals:
                rule_totals[matched_rule.id] = [matched_rule, 0.0]
            rule_totals[matched_rule.id][1] += amount
            rule_details.append((line, matched_rule, amount))
        total = 0.0
        first_rule = self.env["commission.rule"]
        for rule, amount in rule_totals.values():
            if not first_rule:
                first_rule = rule
            if rule.is_capped:
                amount = min(amount, rule.max_commission or 0.0)
            total += amount
        total = self.currency_id.round(total)
        if not total:
            return self.env["purchase.order.line"]

        purchase_order = self._get_commission_purchase_order()
        product = first_rule.plan_id.product_id or self.env.ref(
            "partner_commission.product_commission", raise_if_not_found=False
        )
        purchase_line = self.env["purchase.order.line"].sudo().create(
            {
                "order_id": purchase_order.id,
                "product_id": product.id,
                "name": self._get_commission_description(rule_details),
                "product_qty": 1.0,
                "qty_received": 1.0,
                "price_unit": total,
                "date_planned": fields.Datetime.now(),
                "uom_id": product.uom_id.id,
                "tax_ids": [(6, 0, [])],
            }
        )
        self.commission_po_line_id = purchase_line.id
        purchase_order.message_post(
            body=_(
                "Commission line added for invoice %s: %s %s.",
                self.name,
                total,
                self.currency_id.display_name,
            )
        )
        return purchase_line

    def _refund_commission(self):
        for move in self:
            if move.move_type != "out_refund" or move.commission_po_line_id:
                continue
            original = move.reversed_entry_id
            original_line = original.commission_po_line_id
            if not original_line or not original_line.price_unit:
                continue
            if not move.referrer_id and original.referrer_id:
                move.referrer_id = original.referrer_id
            if move.referrer_id:
                purchase_order = move._get_commission_purchase_order()
            else:
                purchase_order = original_line.order_id
                if purchase_order.state != "draft":
                    continue
            product = original_line.product_id or self.env.ref(
                "partner_commission.product_commission", raise_if_not_found=False
            )
            purchase_line = self.env["purchase.order.line"].sudo().create(
                {
                    "order_id": purchase_order.id,
                    "product_id": product.id,
                    "name": _(
                        "Commission reversal for credit note %s (reverses invoice %s)",
                        move.name,
                        original.name,
                    ),
                    "product_qty": 1.0,
                    "qty_received": 1.0,
                    "price_unit": -original_line.price_unit,
                    "date_planned": fields.Datetime.now(),
                    "uom_id": product.uom_id.id,
                    "tax_ids": [(6, 0, [])],
                }
            )
            move.commission_po_line_id = purchase_line.id
            purchase_order.message_post(
                body=_(
                    "Commission reversed for credit note %s: %s %s.",
                    move.name,
                    -original_line.price_unit,
                    move.currency_id.display_name,
                )
            )
        return None

    def _make_commission(self):
        for move in self:
            if move.move_type == "out_invoice":
                move._make_invoice_commission()
            elif move.move_type == "out_refund":
                move._refund_commission()
        return None

    def _reverse_moves(self, default_values_list=None, cancel=False):
        if not default_values_list:
            default_values_list = [{} for _move in self]
        augmented_values = []
        for move, values in zip(self, default_values_list, strict=False):
            values = dict(values or {})
            values.setdefault("referrer_id", move.referrer_id.id)
            augmented_values.append(values)
        return super()._reverse_moves(
            default_values_list=augmented_values, cancel=cancel
        )

    def _invoice_paid_hook(self):
        result = super()._invoice_paid_hook()
        for move in self:
            if move.move_type == "out_invoice":
                if move.referrer_id and not move.commission_po_line_id:
                    move._make_commission()
            elif move.move_type == "out_refund":
                if move.reversed_entry_id.commission_po_line_id:
                    move._make_commission()
        return result

    def button_draft(self):
        result = super().button_draft()
        for move in self:
            if move.move_type != "out_refund":
                continue
            referrer = move.referrer_id or move.reversed_entry_id.referrer_id
            if not referrer:
                continue
            domain = [
                ("partner_id", "=", referrer.id),
                ("company_id", "=", move.company_id.id),
                ("currency_id", "=", move.currency_id.id),
                ("purchase_type", "=", "commission"),
                ("state", "=", "draft"),
            ]
            purchase_orders = self.env["purchase.order"].sudo().search(domain)
            if not purchase_orders:
                continue
            move.message_post(
                body=_(
                    "This credit note was reset to draft while draft commission "
                    "purchase order(s) %s exist for %s. Review them for duplicate refund lines.",
                    ", ".join(purchase_orders.mapped("name")),
                    referrer.display_name,
                )
            )
        return result
