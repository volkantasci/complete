# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ProductTemplate(models.Model):
    _inherit = "product.template"

    planning_enabled = fields.Boolean(string="Plan Services",
        compute="_compute_planning_enabled",
        store=True,
        readonly=False,
        help="Automatically create an unscheduled planning shift for each "
        "confirmed sales order line of this service.",
    )
    planning_role_id = fields.Many2one(
        "planning.role",
        string="Planning Role",
        index="btree_not_null",
        ondelete="set null",
        help="Role required on the shifts generated for this service.",
    )

    @api.depends("planning_role_id")
    def _compute_planning_enabled(self) -> None:
        for template in self:
            template.planning_enabled = bool(template.planning_role_id)

    @api.constrains("planning_enabled", "type")
    def _check_planning_product_is_service(self) -> None:
        for product in self:
            if product.planning_enabled and product.type != "service":
                raise ValidationError(_(
                    "Plan Services requires a Service product. Convert %s to a "
                    "service or disable Plan Services.",
                    product.display_name,
                ))