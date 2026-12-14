# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models


class PlanningRole(models.Model):
    _inherit = "planning.role"

    product_ids = fields.One2many(
        "product.template",
        "planning_role_id",
        string="Services",
        help="Services configured to plan this role on confirmed sales orders.",
    )

    @api.model
    def _ensure_uom_hours(self):
        """Make sure the reference Hour unit of measure exists.

        Hour-based planning converts sold quantities to hours through
        ``uom.product_uom_hour``. The record ships with the ``uom`` module;
        this guard keeps installs with trimmed reference data working. It is
        invoked from ``data/planning_role_data.xml`` and is idempotent.
        """
        hour_uom = self.env.ref("uom.product_uom_hour", raise_if_not_found=False)
        if hour_uom:
            return hour_uom
        category = self.env["uom.uom.category"].search([], limit=1)
        if not category:
            category = self.env["uom.uom.category"].create({"name": _("Working Time")})
        return self.env["uom.uom"].create(
            {"name": _("Hours"), "category_id": category.id, "relative_factor": 1.0}
        )