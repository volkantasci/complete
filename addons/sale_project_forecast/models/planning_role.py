# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class PlanningRole(models.Model):
    _inherit = "planning.role"

    product_ids = fields.One2many(
        "product.template",
        "planning_role_id",
        string="Services",
        domain=[
            "|",
            ("invoice_policy", "!=", "delivery"),
            ("service_type", "not in", ("manual", "milestones")),
        ],
        help="Services configured to plan this role on confirmed sales "
        "orders. Manual and milestone delivery services are excluded.",
    )