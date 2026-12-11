# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import api, fields, models

_MULTI_WH_GROUP = "stock.group_stock_multi_warehouses"


def _first_company_warehouse(env, company_id: int):
    return env["stock.warehouse"].search([("company_id", "=", company_id)], order="id asc", limit=1)


class WarehouseRoutedApprovalLine(models.Model):
    _inherit = "approval.product.line"

    def _default_warehouse_id(self):
        comp_id = self.env.context.get("default_company_id") or self.env.company.id
        return _first_company_warehouse(self.env, int(comp_id))

    warehouse_id = fields.Many2one(
        "stock.warehouse",
        string="Warehouse",
        check_company=True,
        default=_default_warehouse_id,
    )

    @api.onchange("company_id")
    def _sync_warehouse_with_company(self):
        for row in self:
            if row.company_id and (
                not row.warehouse_id or row.warehouse_id.company_id != row.company_id
            ):
                row.warehouse_id = _first_company_warehouse(self.env, row.company_id.id)

    def _get_picking_type(self):
        self.ensure_one()
        chosen = self.warehouse_id
        if not chosen:
            company = self.company_id or self.approval_request_id.company_id or self.env.company
            chosen = _first_company_warehouse(self.env, company.id)
        return chosen.in_type_id if chosen else self.env["stock.picking.type"]

    def _get_purchase_orders_domain(self, vendor) -> list[tuple]:
        criteria = list(super()._get_purchase_orders_domain(vendor))
        receipt_type = self._get_picking_type()
        if receipt_type:
            criteria.append(("picking_type_id", "=", receipt_type.id))
        return criteria

    def _get_purchase_order_values(self, vendor) -> dict:
        payload = dict(super()._get_purchase_order_values(vendor))
        receipt_type = self._get_picking_type()
        if receipt_type:
            payload["picking_type_id"] = receipt_type.id
        return payload


class WarehouseRoutedApprovalRequest(models.Model):
    _inherit = "approval.request"

    hide_location = fields.Boolean(
        string="Hide Location",
        compute="_compute_hide_location",
    )

    @api.depends_context("uid")
    @api.depends("has_location", "create_rfq")
    def _compute_hide_location(self) -> None:
        multi_wh = self.env.user.has_group(_MULTI_WH_GROUP)
        for req in self:
            req.hide_location = req.has_location == "no" or (multi_wh and req.create_rfq)
