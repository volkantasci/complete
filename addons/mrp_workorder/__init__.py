# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command

from . import controllers, models, wizard


def post_init_shop_floor_defaults(env):
    """Initialize Shop Floor defaults, light-user group implications, and step types."""
    icp = env["ir.config_parameter"].sudo()
    if not icp.get_str("mrp_workorder.wo_shop_floor_maximum_card_count"):
        icp.set_int("mrp_workorder.wo_shop_floor_maximum_card_count", 40)

    base_user = env.ref("base.group_user", raise_if_not_found=False)
    sf_group = env.ref("mrp_workorder.group_mrp_wo_shop_floor", raise_if_not_found=False)
    if base_user and sf_group and sf_group not in base_user.implied_ids:
        base_user.sudo().write({"implied_ids": [Command.link(sf_group.id)]})

    byprod_group = env.ref("mrp.group_mrp_byproducts", raise_if_not_found=False)
    byprod_step = env.ref("mrp_workorder.test_type_register_byproducts", raise_if_not_found=False)
    if byprod_step and byprod_group and base_user:
        enabled = byprod_group in base_user.implied_ids
        byprod_step.sudo().write({"active": enabled})
