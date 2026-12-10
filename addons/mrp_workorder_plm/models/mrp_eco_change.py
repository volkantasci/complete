# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import _, api, models
from odoo import fields as of

_MODEL_ROUTING_CHANGE = "mrp.eco.routing.change"
_MODEL_POINT = "quality.point"


class PlmWorkorderEcoRoutingChange(models.Model):
    _inherit = _MODEL_ROUTING_CHANGE

    quality_point_id = of.Many2one(
        _MODEL_POINT,
        string="New Instruction",
        ondelete="cascade",
    )
    old_quality_point_id = of.Many2one(
        _MODEL_POINT,
        string="Previous Instruction",
        ondelete="set null",
    )
    title = of.Char(related="quality_point_id.title", string="Step Title")
    description_reference = of.Reference(
        selection_add=[(_MODEL_POINT, "Quality Point")],
    )

    @api.depends("quality_point_id", "old_quality_point_id")
    def _compute_description_reference(self) -> None:
        super()._compute_description_reference()
        for entry in self:
            target = entry.quality_point_id or entry.old_quality_point_id
            if target:
                entry.description_reference = target

    @api.depends(
        "quality_point_id",
        "quality_point_id.title",
        "quality_point_id.test_type_id.name",
        "old_quality_point_id",
        "old_quality_point_id.title",
        "old_quality_point_id.test_type_id.name",
    )
    def _compute_op_notes(self) -> None:
        super()._compute_op_notes()
        for entry in self:
            cur_pt = entry.quality_point_id
            prev_pt = entry.old_quality_point_id
            if cur_pt and prev_pt:
                entry.description = _(
                    "Update: %(title)s - Type: %(before)s -> %(after)s",
                    title=cur_pt.title or cur_pt.name,
                    before=prev_pt.test_type_id.name or "",
                    after=cur_pt.test_type_id.name or "",
                )
            elif cur_pt:
                entry.description = _(
                    "Add: %(title)s - Type: %(kind)s",
                    title=cur_pt.title or cur_pt.name,
                    kind=cur_pt.test_type_id.name or "",
                )
            elif prev_pt:
                entry.description = _(
                    "Delete: %(title)s - Type: %(kind)s",
                    title=prev_pt.title or prev_pt.name,
                    kind=prev_pt.test_type_id.name or "",
                )
