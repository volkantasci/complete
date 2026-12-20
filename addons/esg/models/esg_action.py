# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class EsgActionValueHistory(models.Model,):
    _name = "esg.action.value.history"
    _description = "ESG Action Progress Value"
    _order = "date desc, id desc"

    action_id = fields.Many2one(
        "esg.action", string="Action", required=True, ondelete="cascade", index=True
    )
    date = fields.Date(
        string="Date", required=True, default=fields.Date.context_today
    )
    value = fields.Float(string="Value", required=True)


class EsgAction(models.Model,):
    _name = "esg.action"
    _description = "ESG Sustainability Action"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "priority desc, id desc"

    active = fields.Boolean(default=True)
    name = fields.Char(string="Action", required=True, tracking=True)
    metric_id = fields.Many2one("esg.metric", string="Metric", index=True, ondelete="set null")
    esrs_id = fields.Many2one(
        "esg.esrs",
        string="ESRS Requirement",
        related="metric_id.esrs_id",
        store=True,
        readonly=True,
    )
    tag_ids = fields.Many2many(
        "esg.tag",
        relation="esg_action_tag_rel",
        column1="action_id",
        column2="tag_id",
        string="Tags",
    )
    priority = fields.Selection(
        selection=[
            ("0", "Low"),
            ("1", "Medium"),
            ("2", "High"),
            ("3", "Very High"),
        ],
        string="Priority",
        default="0",
        tracking=True,
    )
    responsible_user_id = fields.Many2one(
        "res.users", string="Responsible", default=lambda self: self.env.user
    )
    company_id = fields.Many2one(
        "res.company", string="Company", required=True, default=lambda self: self.env.company
    )
    description = fields.Html(string="Description")
    measure_type = (fields.Selection(
        selection=[("physically", "Physical"), ("monetary", "Monetary")],
        string="Measure Type",
        required=True,
        default="physically",
    ))
    uom_id = fields.Many2one("uom.uom", string="Unit of Measure")
    currency_id = fields.Many2one("res.currency", string="Currency")
    baseline_value = fields.Float(string="Baseline Value", digits="ESG Value", default=0.0)
    baseline_start_date = fields.Date(string="Baseline Start Date")
    baseline_end_date = fields.Date(string="Baseline End Date")
    target_value = fields.Float(string="Target Value", digits="ESG Value", default=0.0)
    target_start_date = fields.Date(string="Target Start Date")
    target_end_date = fields.Date(string="Target End Date")
    value_history_ids = fields.One2many(
        "esg.action.value.history", "action_id", string="Value History"
    )
    current_value = fields.Float(
        string="Current Value", compute="_compute_current_value", store=True, digits="ESG Value"
    )
    current_value_date = fields.Date(
        string="Current Value Date", compute="_compute_current_value", store=True
    )
    has_target = fields.Boolean(
        string="Has Target", compute="_compute_has_target", search="_search_has_target"
    )
    is_reached = fields.Boolean(
        string="Reached", compute="_compute_is_reached", store=True, readonly=False
    )

    @api.depends(
        "value_history_ids.date",
        "value_history_ids.value",
        "baseline_value",
        "baseline_start_date",
    )
    def _compute_current_value(self,):
        for action in self:
            history = action.value_history_ids.sorted(
                key=lambda item: (item.date or fields.Date.from_string("1900-01-01"), item.id),
                reverse=True,
            )
            if history:
                action.current_value = history[0].value
                action.current_value_date = history[0].date
            else:
                action.current_value = action.baseline_value or 0.0
                action.current_value_date = action.baseline_start_date or False

    @api.depends(
        "baseline_value",
        "target_value",
        "baseline_start_date",
        "baseline_end_date",
        "target_start_date",
        "target_end_date",
        "value_history_ids",
    )
    def _compute_has_target(self,):
        for action in self:
            action.has_target = bool(
                action.value_history_ids
                or action.baseline_value
                or action.target_value
                or action.baseline_start_date
                or action.baseline_end_date
                or action.target_start_date
                or action.target_end_date
            )

    @api.model
    def _search_has_target(self, operator, value,):
        vals = set(value) if isinstance(value, (list, tuple, set)) else {bool(value)}
        if vals == {True, False}:
            return []
        want = (True in vals) if operator in ("=", "==", "in") else (False in vals)
        matching = self.search([]).filtered(lambda action: action.has_target == want)
        return [("id", "in" if want else "not in", matching.ids)]

    @api.depends("has_target", "baseline_value", "target_value", "current_value")
    def _compute_is_reached(self,):
        for action in self:
            if not action.has_target:
                action.is_reached = False
            elif (action.target_value >= action.baseline_value):
                action.is_reached = (action.current_value or 0.0) >= (action.target_value or 0.0)
            else:
                action.is_reached = (action.current_value or 0.0) <= (action.target_value or 0.0)

    def action_view_esg_metric(self,):
        self.ensure_one()
        if not self.metric_id:
            return False
        return {
            "type": "ir.actions.act_window",
            "name": self.metric_id.display_name,
            "res_model": "esg.metric",
            "res_id": self.metric_id.id,
            "view_mode": "form",
            "views": [(False, "form")],
        }
