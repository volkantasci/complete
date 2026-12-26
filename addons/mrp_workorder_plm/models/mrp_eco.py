# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from odoo import Command, api, models
from odoo.addons.mrp_plm.models.mrp_eco import _pair_sequences_fifo

_MODEL_ECO = "mrp.eco"


def _step_identity(point: Any) -> tuple[str, str, int]:
    return (point.title or "", str(point.note or "").strip(), point.sequence or 0)


class PlmWorkorderEco(models.Model):
    _inherit = _MODEL_ECO

    @api.depends(
        "bom_id.operation_ids.quality_point_ids",
        "bom_id.operation_ids.quality_point_ids.test_type_id",
        "bom_id.operation_ids.quality_point_ids.title",
        "bom_id.operation_ids.quality_point_ids.note",
        "bom_id.operation_ids.quality_point_ids.sequence",
        "new_bom_id.operation_ids.quality_point_ids",
        "new_bom_id.operation_ids.quality_point_ids.test_type_id",
        "new_bom_id.operation_ids.quality_point_ids.title",
        "new_bom_id.operation_ids.quality_point_ids.note",
        "new_bom_id.operation_ids.quality_point_ids.sequence",
    )
    def _compute_routing_change_ids(self) -> None:
        super()._compute_routing_change_ids()

    def _prepare_detailed_change_commands(self, old_bom: Any, new_bom: Any) -> list[Any]:
        commands = list(super()._prepare_detailed_change_commands(old_bom, new_bom))
        paired_ops, _added_ops, _removed_ops = _pair_sequences_fifo(
            old_bom.operation_ids,
            new_bom.operation_ids,
            lambda op: op._get_sync_values(),
        )
        for old_op, new_op in paired_ops:
            old_pts = old_op.quality_point_ids.sorted(key=lambda p: (p.sequence, p.id))
            new_pts = new_op.quality_point_ids.sorted(key=lambda p: (p.sequence, p.id))
            matched_pts, added_pts, removed_pts = _pair_sequences_fifo(
                old_pts, new_pts, _step_identity
            )
            wc_id = new_op.workcenter_id.id
            for old_pt, new_pt in matched_pts:
                if old_pt.test_type_id != new_pt.test_type_id:
                    commands.append(
                        Command.create(
                            {
                                "change_type": "update",
                                "workcenter_id": wc_id,
                                "operation_id": new_op.id,
                                "old_operation_id": old_op.id,
                                "quality_point_id": new_pt.id,
                                "old_quality_point_id": old_pt.id,
                            }
                        )
                    )
            for new_pt in added_pts:
                commands.append(
                    Command.create(
                        {
                            "change_type": "update",
                            "workcenter_id": wc_id,
                            "operation_id": new_op.id,
                            "old_operation_id": old_op.id,
                            "quality_point_id": new_pt.id,
                            "old_quality_point_id": False,
                        }
                    )
                )
            for old_pt in removed_pts:
                commands.append(
                    Command.create(
                        {
                            "change_type": "update",
                            "workcenter_id": wc_id,
                            "operation_id": new_op.id,
                            "old_operation_id": old_op.id,
                            "quality_point_id": False,
                            "old_quality_point_id": old_pt.id,
                        }
                    )
                )
        return commands
