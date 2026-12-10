# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from odoo import models
from odoo.addons.mrp_plm.models.mrp_eco import _pair_sequences_fifo

_MODEL_MO = "mrp.production"


class PlmWorkorderProduction(models.Model):
    _inherit = _MODEL_MO

    def _create_revision_bom(self) -> Any:
        revision = super()._create_revision_bom()
        baseline = self.bom_id
        if not baseline or not baseline.operation_ids or not revision.operation_ids:
            return revision
        line_by_product = {ln.product_id.id: ln.id for ln in revision.bom_line_ids}
        byp_by_product = {bp.product_id.id: bp.id for bp in revision.byproduct_ids}
        paired_ops, _extra, _missing = _pair_sequences_fifo(
            baseline.operation_ids,
            revision.operation_ids,
            lambda op: op._get_sync_values(),
        )
        for src_op, dst_op in paired_ops:
            for src_pt in src_op.quality_point_ids.sorted(key=lambda p: (p.sequence, p.id)):
                overrides: dict[str, Any] = {
                    "operation_id": dst_op.id,
                    "sequence": src_pt.sequence,
                }
                if src_pt.bom_line_id:
                    overrides["bom_line_id"] = line_by_product.get(
                        src_pt.bom_line_id.product_id.id, False
                    )
                if src_pt.byproduct_id:
                    overrides["byproduct_id"] = byp_by_product.get(
                        src_pt.byproduct_id.product_id.id, False
                    )
                src_pt.sudo().with_context(plm_skip_rebase=True).copy(overrides)
        return revision
