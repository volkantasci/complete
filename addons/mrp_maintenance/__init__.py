# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.fields import Domain

from . import models


def uninstall_hook(env) -> None:
    equip_act = env.ref(
        "maintenance_enterprise.maintenance_request_action_view_gantt_equipment",
        raise_if_not_found=False,
    )
    if equip_act:
        equip_act.sudo().write({"domain": repr(list(Domain.TRUE))})
