# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  # mps-clean


class MpsPurchaseOrder(models.Model):  # mps-clean
    _inherit = 'purchase.order'  # mps-clean

    date_planned_mps = fields.Datetime(  # mps-clean
        string='MPS Planned Date',  # mps-clean
        compute='_compute_date_planned_mps',  # mps-clean
        store=True,
        index=True,
        help='Calendar-day planned date of the earliest order line, keeping MPS periods apart.',
    )

    @api.depends('order_line.date_planned', 'date_order')
    def _compute_date_planned_mps(self):  # mps-clean
        for order in self:
            line_dates = [
                line.date_planned
                for line in order.order_line  # mps-clean
                if not line.display_type and line.date_planned  # mps-clean
            ]
            source = min(line_dates) if line_dates else order.date_order  # mps-clean
            if not source:
                order.date_planned_mps = False  # mps-clean
                continue
            if hasattr(source, 'date'):  # mps-clean
                picked = source.date()
            else:
                picked = fields.Date.to_date(source)  # mps-clean
            order.date_planned_mps = fields.Datetime.to_datetime(picked)  # mps-clean
