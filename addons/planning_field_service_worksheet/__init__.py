# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command

from . import models


def post_init(env):
    """Turn on the customer report feature when sales/timesheets is absent."""
    env["planning.analysis.report"].sudo().init()
    slot_model = env["planning.slot"]
    if "under_warranty" in slot_model._fields:
        return
    group = env.ref("planning.group_field_service_allow_customer_report", raise_if_not_found=False)
    base_user = env.ref("base.group_user", raise_if_not_found=False)
    if group and base_user and group not in base_user.implied_ids:
        base_user.sudo().write({"implied_ids": [Command.link(group.id)]})


def uninstall_hook(env):
    """Keep the customer report only while another bridge still needs it."""
    if "planning_field_service" not in env or "planning_field_service_sale_timesheet" in env:
        return
    group = env.ref("planning.group_field_service_allow_customer_report", raise_if_not_found=False)
    base_user = env.ref("base.group_user", raise_if_not_found=False)
    if group and base_user and group in base_user.implied_ids:
        base_user.sudo().write({"implied_ids": [Command.unlink(group.id)]})
        group.sudo().write({"user_ids": [Command.clear()]})
