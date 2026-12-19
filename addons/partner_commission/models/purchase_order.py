# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    purchase_type = fields.Selection(
        selection=[
            ("procurement", "Procurement"),
            ("commission", "Commission"),
        ],
        string="Purchase Type",
        required=True,
        default="procurement",
        index=True,
    )
    invoice_commission_count = fields.Integer(string="Source Invoices",
        compute="_compute_invoice_commission_count",
    )

    @api.depends("order_line")
    def _compute_invoice_commission_count(self):
        counts = {}
        if self.ids:
            grouped = (
                self.env["account.move"]
                .sudo()
                ._read_group(
                    [("commission_po_line_id.order_id", "in", self.ids)],
                    ["commission_po_line_id"],
                    ["__count"],
                )
            )
            for line, count in grouped:
                if line and line.order_id:
                    order_id = line.order_id.id
                    counts[order_id] = counts.get(order_id, 0) + count
        for order in self:
            order.invoice_commission_count = counts.get(order.id, 0)

    def action_view_customer_invoices(self) -> dict:
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id(
            "partner_commission.action_view_customer_invoices"
        )
        invoices = self.env["account.move"].search(
            [("commission_po_line_id.order_id", "=", self.id)]
        )
        action["domain"] = [("id", "in", invoices.ids)]
        if len(invoices) == 1:
            action.update(
                {
                    "views": [(False, "form")],
                    "view_mode": "form",
                    "res_id": invoices.id,
                }
            )
        else:
            action["view_mode"] = "list,form"
            action["views"] = [(False, "list"), (False, "form")]
        return action

    @api.model
    def _commission_po_due(self, frequency, today):
        if frequency == "weekly":
            return today.weekday() == 0
        if frequency == "monthly":
            return today.day == 1
        if frequency == "quarterly":
            return today.day == 1 and today.month in (1, 4, 7, 10)
        return False

    @api.model
    def _commit_commission_progress(self):
        commit = self.env.cr.commit
        if getattr(commit, "__name__", "") == "forbidden":
            return
        commit()

    @api.model
    def _cron_confirm_purchase_orders(self) -> bool:
        today = fields.Date.context_today(self)
        companies = self.env["res.company"].sudo().search([])
        for company in companies:
            po_frequency = company.commission_automatic_po_frequency
            if not self._commission_po_due(po_frequency, today):
                continue
            minimum = company.commission_po_minimum or 0.0
            domain = [
                ("company_id", "=", company.id),
                ("purchase_type", "=", "commission"),
                ("state", "=", "draft"),
                ("amount_total", ">=", minimum),
            ]
            purchase_orders = self.env["purchase.order"].sudo().search(domain)
            for purchase_order in purchase_orders:
                self.env.cr.execute(
                    "SELECT state, amount_total FROM purchase_order WHERE id = %s FOR UPDATE",
                    [purchase_order.id],
                )
                row = self.env.cr.fetchone()
                if not row or row[0] != "draft" or row[1] < minimum:
                    continue
                order = self.env["purchase.order"].sudo().browse(purchase_order.id)
                order.invalidate_recordset(["state", "amount_total"])
                order.button_confirm()
                if order.state == "purchase":
                    template = self.env.ref(
                        "purchase.email_template_edi_purchase_done",
                        raise_if_not_found=False,
                    )
                    if template:
                        template.sudo().send_mail(order.id, force_send=False)
                self._commit_commission_progress()
        return True
