# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import models


def uninstall_hook(env) -> None:
    batch_act = env.ref("stock.stock_picking_batch_action", raise_if_not_found=False)
    if batch_act:
        batch_act.sudo().write({"view_mode": "list,kanban,form"})
