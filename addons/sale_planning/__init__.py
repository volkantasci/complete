# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import models, report


def uninstall_hook(env):
    """Remove sale-planning shift artifacts when the module is uninstalled.

    Undated shifts (missing a start or end timestamp) exist to carry unsold or
    unscheduled sales hours; without this module they serve no purpose, so
    every such row is deleted (R20).

    The ``NOT NULL`` constraints on ``planning_slot.start_datetime`` and
    ``planning_slot.end_datetime`` are intentionally NOT restored: base
    Planning keeps both columns nullable by design (the Gantt unscheduled
    side panel and ``action_unschedule`` rely on undated shifts), so
    re-adding them here would break the base app. Nothing in this module
    ever dropped them, hence there is nothing to restore.
    """
    slots = env["planning.slot"].sudo().search([
        "|",
        ("start_datetime", "=", False),
        ("end_datetime", "=", False),
    ])
    if slots:
        slots.unlink()