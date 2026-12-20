# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class EsgEmissionSource(models.Model,):
    _name = "esg.emission.source"
    _description = "Emission Source"
    _parent_name = "parent_id"
    _parent_store = True
    _order = "level desc, sequence, name, id"
    _rec_name = "complete_name"

    sequence = fields.Integer(default=10)
    name = fields.Char(string="Emission Source", required=True, translate=True)
    parent_id = fields.Many2one(
        comodel_name="esg.emission.source",
        string="Parent Source",
        ondelete="cascade",
        index=True,
    )
    child_ids = fields.One2many("esg.emission.source", "parent_id", string="Child Sources")
    parent_path = fields.Char(index=True)
    complete_name = fields.Char(
        string="Full Path",
        compute="_compute_complete_name",
        search="_search_complete_name",
        recursive=True,
    )
    scope = fields.Selection(
        selection=[
            ("direct", "Scope 1: Direct"),
            ("indirect", "Scope 2: Indirect"),
            ("indirect_others", "Scope 3: Others Indirect"),
        ],
        string="Scope",
        compute="_compute_scope",
        store=True,
        readonly=False,
        recursive=True,
    )
    emission_factor_ids = fields.One2many(
        "esg.emission.factor", "source_id", string="Emission Factors"
    )
    activity_flow_direct_indirect = (fields.Selection(
        selection=[("company_reporting", "Company Reporting"), ("upstream", "Upstream")],
        string="Direct / Indirect Activity Flow",
    ))
    activity_flow_indirect_others = (fields.Selection(
        selection=[("upstream", "Upstream"), ("downstream", "Downstream")],
        string="Indirect Other Activity Flow",
    ))
    activity_flow = (fields.Selection(
        selection=[
            ("company_reporting", "Company Reporting"),
            ("upstream", "Upstream"),
            ("downstream", "Downstream"),
        ],
        string="Activity Flow",
        compute="_compute_activity_flow",
        store=True,
    ))
    level = fields.Integer(string="Level", compute="_compute_level", store=True, recursive=True)

    @api.depends("name", "parent_id.complete_name")
    def _compute_complete_name(self):
        for source in self:
            if source.parent_id:
                source.complete_name = f"{source.parent_id.complete_name} / {source.name}"
            else:
                source.complete_name = source.name

    def _search_complete_name(self, operator, value):
        if operator in ("ilike", "like", "=like", "=ilike"):
            matches = self.sudo().search([("name", operator, value)])
            ids = set(matches.ids)
            for source in matches:
                ids.update(self.sudo().search([("id", "child_of", source.id)]).ids)
            if not ids and isinstance(value, str) and "/" in value:
                needle = value.lower()
                ids = {
                    source.id
                    for source in self.sudo().search([])
                    if needle in (source.complete_name or "").lower()
                }
            return [("id", "in", list(ids))]
        return [("name", operator, value)]

    @api.depends("parent_id.scope")
    def _compute_scope(self):
        for source in self:
            if source.parent_id and source.parent_id.scope:
                source.scope = (source.parent_id.scope)
            elif not source.scope:
                source.scope = False

    @api.depends("parent_id.level")
    def _compute_level(self):
        for source in self:
            source.level = (source.parent_id.level + 1) if source.parent_id else 0

    @api.depends(
        "scope", "activity_flow_direct_indirect", "activity_flow_indirect_others"
    )
    def _compute_activity_flow(self,):
        for source in self:
            if source.scope == "indirect_others":
                source.activity_flow = source.activity_flow_indirect_others or "upstream"
            else:
                source.activity_flow = source.activity_flow_direct_indirect or "company_reporting"
