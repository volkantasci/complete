# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class MpsPurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    date_planned_mps = fields.Datetime(
        string='MPS Planned Date',
        compute='_compute_date_planned_mps',
        store=True,
        index=True,
        help='Calendar-day planned date of the earliest order line, keeping MPS periods apart.',
    )

    @api.depends('order_line.date_planned', 'date_order')
    def _compute_date_planned_mps(self):
        for order in self:
            line_dates = [
                line.date_planned
                for line in order.order_line
                if not line.display_type and line.date_planned
            ]
            source = min(line_dates) if line_dates else order.date_order
            if not source:
                order.date_planned_mps = False
                continue
            if hasattr(source, 'date'):
                picked = source.date()
            else:
                picked = fields.Date.to_date(source)
            order.date_planned_mps = fields.Datetime.to_datetime(picked)