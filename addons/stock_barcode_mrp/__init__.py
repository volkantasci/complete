# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from . import controllers, models, wizard


def restore_barcode_operation_types(env: Any) -> None:
    """Reset the base Barcode Operations window domain upon module uninstall."""
    kanban_action = env.ref(
        "stock_barcode.stock_picking_type_action_kanban", raise_if_not_found=False
    )
    if kanban_action:
        kanban_action.sudo().write(
            {"domain": "[('code', 'in', ('incoming', 'outgoing', 'internal'))]"}
        )
