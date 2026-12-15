# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command

from . import controllers, models


def post_init(env):
    """Enable the customer report, seed travel/product defaults on companies."""
    env["planning.analysis.report"].sudo().init()
    slot_model = env["planning.slot"]
    if "worksheet_template_id" not in slot_model._fields:
        group = env.ref(
            "planning.group_field_service_allow_customer_report", raise_if_not_found=False
        )
        base_user = env.ref("base.group_user", raise_if_not_found=False)
        if group and base_user and group not in base_user.implied_ids:
            base_user.sudo().write({"implied_ids": [Command.link(group.id)]})
    material_group = env.ref(
        "planning.group_field_service_allow_material", raise_if_not_found=False
    )
    base_user = env.ref("base.group_user", raise_if_not_found=False)
    if material_group and base_user and material_group not in base_user.implied_ids:
        base_user.sudo().write({"implied_ids": [Command.link(material_group.id)]})
    travel_product = env.ref(
        "planning_field_service_sale_timesheet.field_service_product_travel_invoice",
        raise_if_not_found=False,
    )
    project = env.ref("planning_field_service_sale_timesheet.fsm_project", raise_if_not_found=False)
    values = {}
    if travel_product:
        values["travel_time_invoicing_product_id"] = travel_product.id
    if project:
        values["planning_project_id"] = project.id
    if values:
        env["res.company"].sudo().search([]).write(values)


def uninstall_hook(env):
    """Drop the customer report only when the worksheet bridge is absent too."""
    if "planning_field_service" not in env or "planning_field_service_worksheet" in env:
        return
    group = env.ref("planning.group_field_service_allow_customer_report", raise_if_not_found=False)
    base_user = env.ref("base.group_user", raise_if_not_found=False)
    if group and base_user and group in base_user.implied_ids:
        base_user.sudo().write({"implied_ids": [Command.unlink(group.id)]})
        group.sudo().write({"user_ids": [Command.clear()]})
