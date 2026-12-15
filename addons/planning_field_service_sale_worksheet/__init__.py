# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import models


def post_init(env):
    """Attach the default shift worksheet template to the seeded service product."""
    template = env.ref(
        "planning_field_service_worksheet.field_service_worksheet_template_default",
        raise_if_not_found=False,
    )
    if not template:
        template = (
            env["worksheet.template"]
            .sudo()
            .search([("res_model", "=", "planning.slot")], order="id asc", limit=1)
        )
    if not template:
        return
    products = (
        env["product.template"]
        .sudo()
        .search([("planning_enabled", "=", True), ("type", "=", "service")])
    )
    seeded = env.ref(
        "planning_field_service_sale_timesheet.field_service_product", raise_if_not_found=False
    )
    if seeded and seeded.product_tmpl_id not in products:
        products |= seeded.product_tmpl_id
    for product in products.filtered(lambda p: not p.worksheet_template_id):
        product.worksheet_template_id = template
