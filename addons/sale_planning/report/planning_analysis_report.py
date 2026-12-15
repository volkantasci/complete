# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class SalePlanningAnalysisReport(models.Model):
    _inherit = "planning.analysis.report"

    sale_order_id = fields.Many2one(
        "sale.order",
        string="Sales Order",
        readonly=True,
    )
    sale_line_id = fields.Many2one(
        "sale.order.line",
        string="Sales Order Item",
        readonly=True,
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Customer",
        readonly=True,
    )
    role_ids = fields.Many2many(
        "planning.role",
        string="Roles",
        readonly=True,
        compute="_compute_report_role_ids",
        search="_search_report_role_ids",
    )
    role_product_ids = fields.Many2many(
        "product.template",
        string="Role Services",
        readonly=True,
        compute="_compute_report_role_product_ids",
        search="_search_report_role_product_ids",
    )

    def _select(self) -> str:
        """Expose the sales dimensions of each shift row."""
        base = (
            super()._select()
            + ", s.sale_line_id AS sale_line_id"
            + ", s.sale_order_id AS sale_order_id"
        )
        if "partner_id" in self.env["planning.slot"]._fields and self.env[
            "planning.slot"
        ]._fields["partner_id"].store:
            # A stored customer field on the shift is the canonical source
            # (Field Service / sale_planning realignment in Wave D4).
            return base
        return base + ", so.partner_id AS partner_id"

    def _join(self) -> str:
        return (
            super()._join()
            + " LEFT JOIN sale_order so ON so.id = s.sale_order_id"
        )

    # NOTE: ``_group_by()`` and ``_where()`` are intentionally inherited as-is
    # from Complete's ``planning.analysis.report``: the base ``_where()``
    # already restricts the view to dated shifts (start_datetime IS NOT NULL),
    # and the base view stays row-per-shift (non-aggregated), so the sale
    # dimensions are grouped at read time through ``read_group`` instead of a
    # static ``GROUP BY`` that would invalidate the view. Both hooks remain
    # composable for downstream modules.

    @api.depends("role_id")
    def _compute_report_role_ids(self):
        for row in self:
            row.role_ids = row.role_id if row.role_id else self.env["planning.role"]

    def _search_report_role_ids(self, operator, value):
        return [("role_id", operator, value)]

    @api.depends("role_id")
    def _compute_report_role_product_ids(self):
        for row in self:
            row.role_product_ids = (
                row.role_id.product_ids if row.role_id
                else self.env["product.template"]
            )

    def _search_report_role_product_ids(self, operator, value):
        ids = value if isinstance(value, (list, tuple)) else [value]
        roles = self.env["product.template"].browse(ids).mapped("planning_role_id")
        if operator == "not in":
            return [("role_id", "not in", roles.ids)]
        return [("role_id", "in", roles.ids)]
