# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, fields

from . import models


def post_init(env):
    """Grant lot visibility and backfill equipment on upcoming interventions."""
    equipment_group = env.ref(
        "planning.group_field_service_allow_equipment", raise_if_not_found=False
    )
    base_user = env.ref("base.group_user", raise_if_not_found=False)
    lot_group = env.ref("stock.group_production_lot", raise_if_not_found=False)
    if not (equipment_group and base_user and lot_group):
        return
    if equipment_group not in base_user.implied_ids:
        return
    if lot_group not in base_user.implied_ids:
        base_user.sudo().write({"implied_ids": [Command.link(lot_group.id)]})
    now = fields.Datetime.now()
    slots = env["planning.slot"].search(
        [
            ("partner_id", "!=", False),
            "|",
            ("end_datetime", ">=", now),
            ("end_datetime", "=", False),
        ]
    )
    if slots:
        slots._compute_lot_ids()
        slots.flush_recordset(["lot_ids"])
