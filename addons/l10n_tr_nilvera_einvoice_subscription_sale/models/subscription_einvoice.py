# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import fields, models

ALERT_KEY_MISMATCH = "tr_invalid_subscription_dates"
PERIOD_NODE_TAG = "cac:InvoicePeriod"
START_TAG = "cbc:StartDate"
END_TAG = "cbc:EndDate"


def _compute_cycle_bounds(so_line):
    order = so_line.order_id
    period_start = (
        order.next_invoice_date or order.start_date or fields.Date.context_today(so_line)
    )
    next_cycle = order._step_billing_date(period_start)
    period_end = next_cycle - timedelta(days=1)
    if period_end < period_start:
        return None, None
    return period_start, period_end


def _pick_first_recurring_period(invoice):
    ordered = invoice.invoice_line_ids.sorted(key=lambda ln: (ln.sequence, ln.id))
    for ln in ordered:
        is_rec = bool(ln.product_id and ln.product_id.recurring_invoice)
        if is_rec and ln.deferred_start_date and ln.deferred_end_date:
            return ln.deferred_start_date, ln.deferred_end_date
    return None, None


class TrSubMoveLine(models.Model):
    _inherit = "account.move.line"

    deferred_start_date = fields.Date("Start Date", index="btree_not_null")
    deferred_end_date = fields.Date("End Date", index="btree_not_null")


class TrSubSaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    def _prepare_invoice_line(self, **optional_values):
        payload = super()._prepare_invoice_line(**optional_values)
        already_dated = "deferred_start_date" in payload or "deferred_end_date" in payload
        if not already_dated and self.order_id.is_subscription and self.recurring_invoice:
            start_dt, end_dt = _compute_cycle_bounds(self)
            if start_dt and end_dt:
                payload["deferred_start_date"] = start_dt
                payload["deferred_end_date"] = end_dt
        return payload


class TrSubUblExport(models.AbstractModel):
    _inherit = "account.edi.xml.ubl.tr"

    def _add_invoice_header_nodes(self, document_node, vals):
        super()._add_invoice_header_nodes(document_node, vals)
        inv = vals.get("invoice")
        if not inv:
            return
        start_dt, end_dt = _pick_first_recurring_period(inv)
        if start_dt and end_dt:
            document_node[PERIOD_NODE_TAG] = {
                START_TAG: {"_text": fields.Date.to_string(start_dt)},
                END_TAG: {"_text": fields.Date.to_string(end_dt)},
            }


class TrSubAccountMove(models.Model):
    _inherit = "account.move"

    def _tr_has_mismatched_subscription_dates(self):
        self.ensure_one()
        dated = [
            (ln.deferred_start_date, ln.deferred_end_date)
            for ln in self.invoice_line_ids
            if ln.display_type == "product" and ln.deferred_start_date
        ]
        return len(set(dated)) > 1


class TrSubMoveSend(models.AbstractModel):
    _inherit = "account.move.send"

    def _get_alerts(self, moves, moves_data):
        alerts = super()._get_alerts(moves, moves_data)
        flagged = moves.filtered(
            lambda mv: mv.country_code == "TR" and mv._tr_has_mismatched_subscription_dates()
        )
        if flagged:
            env_tr = self.env._
            alerts[ALERT_KEY_MISMATCH] = {
                "action": flagged._get_records_action(name=env_tr("Subscription Date Mismatch")),
                "action_text": env_tr("View Invoice(s)"),
                "level": "danger",
                "message": env_tr(
                    "Every subscription product line on a Turkish invoice must carry the "
                    "exact same billing start date and end date before transmission."
                ),
            }
        return alerts
