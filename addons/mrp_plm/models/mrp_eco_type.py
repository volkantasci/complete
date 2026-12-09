# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from ast import literal_eval
from random import randint

from odoo import fields, models


class MrpEcoType(models.Model):
    _name = "mrp.eco.type"
    _description = "ECO Type"
    _inherit = ["mail.alias.mixin", "mail.thread"]
    _order = "sequence, id"

    name = fields.Char(string="Name", required=True, translate=True)
    sequence = fields.Integer(string="Sequence")
    color = fields.Integer(string="Color Index", default=1)
    stage_ids = fields.Many2many(
        comodel_name="mrp.eco.stage",
        relation="mrp_eco_stage_type_rel",
        column1="type_id",
        column2="stage_id",
        string="Stages",
    )
    nb_ecos = fields.Integer(
        string="Open Engineering Changes",
        compute="_compute_dashboard_metrics",
    )
    nb_approvals = fields.Integer(
        string="Pending Approvals",
        compute="_compute_dashboard_metrics",
    )
    nb_approvals_my = fields.Integer(
        string="My Pending Approvals",
        compute="_compute_dashboard_metrics",
    )
    nb_validation = fields.Integer(
        string="Ready to Apply",
        compute="_compute_dashboard_metrics",
    )

    def _compute_dashboard_metrics(self):
        eco_model = self.env["mrp.eco"]
        approval_model = self.env["mrp.eco.approval"]
        uid = self.env.uid

        open_counts = dict(
            eco_model._read_group(
                domain=[("type_id", "in", self.ids), ("state", "!=", "done")],
                groupby=["type_id"],
                aggregates=["__count"],
            )
        )
        apply_counts = dict(
            eco_model._read_group(
                domain=[
                    ("type_id", "in", self.ids),
                    ("state", "=", "progress"),
                    ("stage_id.allow_apply_change", "=", True),
                ],
                groupby=["type_id"],
                aggregates=["__count"],
            )
        )
        all_pending_counts = dict(
            eco_model._read_group(
                domain=[
                    ("type_id", "in", self.ids),
                    ("approval_ids.status", "=", "none"),
                    ("approval_ids.is_closed", "=", False),
                ],
                groupby=["type_id"],
                aggregates=["__count"],
            )
        )

        my_pending_approvals = approval_model.search(
            [
                ("eco_id.type_id", "in", self.ids),
                ("eco_id.active", "=", True),
                ("status", "=", "none"),
                ("is_closed", "=", False),
                ("required_user_ids", "in", [uid]),
            ]
        )
        my_ecos_by_type = {}
        for appr in my_pending_approvals:
            my_ecos_by_type.setdefault(appr.eco_id.type_id.id, set()).add(appr.eco_id.id)

        for rec in self:
            rec.nb_ecos = open_counts.get(rec, 0)
            rec.nb_validation = apply_counts.get(rec, 0)
            rec.nb_approvals = all_pending_counts.get(rec, 0)
            rec.nb_approvals_my = len(my_ecos_by_type.get(rec.id, ()))

    def _alias_get_creation_values(self):
        values = super()._alias_get_creation_values()
        values["alias_model_id"] = self.env["ir.model"]._get("mrp.eco").id
        if self.id:
            existing = {}
            if values.get("alias_defaults"):
                try:
                    existing = literal_eval(values["alias_defaults"])
                except (ValueError, SyntaxError):
                    existing = {}
            existing["type_id"] = self.id
            values["alias_defaults"] = repr(existing)
        return values


class MrpEcoTag(models.Model):
    _name = "mrp.eco.tag"
    _description = "ECO Tag"

    def _default_tag_color(self):
        return randint(1, 11)

    name = fields.Char(string="Tag Name", required=True)
    color = fields.Integer(string="Color Index", default=_default_tag_color)

    _name_uniq = models.Constraint(
        "unique (name)",
        "An ECO tag with this name already exists.",
    )
