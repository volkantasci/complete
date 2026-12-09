# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models


class DmRule(models.Model):
    _name = "data_merge.rule"
    _description = "Deduplication Matching Criterion"
    _order = "sequence, field_id"

    @api.model
    def _available_match_modes(self):
        modes = [("exact", _("Exact Match"))]
        if self.env.registry.has_unaccent or self.env.context.get("install_mode"):
            modes.append(("accent", _("Case/Accent Insensitive Match")))
        return modes

    model_id = fields.Many2one(
        "data_merge.model", "Deduplication Rule", index=True, ondelete="cascade", required=True
    )
    res_model_id = fields.Many2one(
        "ir.model", "Target Model", readonly=True, related="model_id.res_model_id", store=True
    )
    field_id = fields.Many2one(
        "ir.model.fields",
        "Unique ID Field",
        domain=(
            "[('model_id', '=', res_model_id), ('store', '=', True), "
            "('ttype', 'in', ('char', 'text', 'many2one'))]"
        ),
        ondelete="cascade",
        required=True,
    )
    match_mode = fields.Selection(
        "_available_match_modes", "Merge If", default="exact", required=True
    )
    sequence = fields.Integer("Sequence", default=1)

    _uniq_model_id_field_id = models.Constraint(
        "UNIQUE(model_id, field_id)",
        "Each field may only appear once within the same deduplication rule.",
    )
