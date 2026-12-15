# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models
from odoo.fields import Domain


class SaleOrderLine(models.Model):
    _name = "sale.order.line"
    _inherit = ["sale.order.line", "timesheet.grid.mixin"]

    def get_allocated_hours_field(self):  # allocated hours field
        return "product_uom_qty"

    def get_worked_hours_fields(self):  # worked hours fields
        return ["qty_delivered"]

    def get_planned_and_worked_hours_domain(self):  # grid domain
        return [("id", "in", self.ids)]

    def _timesheet_compute_delivered_quantity_domain(self):
        domain = super()._timesheet_compute_delivered_quantity_domain()
        if (
            self.env["ir.config_parameter"]
            .sudo()
            .get_str("sale.invoiced_timesheet")
            == "approved"
        ):
            domain = Domain.AND([Domain(domain), Domain("validated", "=", True)])
        return domain
