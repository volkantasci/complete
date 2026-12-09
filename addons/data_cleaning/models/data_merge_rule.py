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
        comodel_name="data_merge.model",
        string="Deduplication Rule",
        required=True,
        index=True,
        ondelete="cascade",
    )
    res_model_id = fields.Many2one(
        comodel_name="ir.model",
        string="Target Model",
        related="model_id.res_model_id",
        store=True,
        readonly=True,
    )
    field_id = fields.Many2one(
        comodel_name="ir.model.fields",
        string="Unique ID Field",
        required=True,
        ondelete="cascade",
        domain=(
            "[('model_id', '=', res_model_id), ('store', '=', True), "
            "('ttype', 'in', ('char', 'text', 'many2one'))]"
        ),
    )
    match_mode = fields.Selection(
        selection="_available_match_modes",
        string="Merge If",
        required=True,
        default="exact",
    )
    sequence = fields.Integer(string="Sequence", default=1)

    _uniq_model_id_field_id = models.Constraint(
        "UNIQUE(model_id, field_id)",
        "Each field may only appear once within the same deduplication rule.",
    )
