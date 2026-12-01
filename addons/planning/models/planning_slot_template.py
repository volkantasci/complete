# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


def _format_float_hour(val: float, compact: bool = False) -> str:
    total_mins = int(round((val or 0.0) * 60))
    hours, mins = divmod(total_mins, 60)
    if compact and mins == 0:
        return str(hours)
    return f"{hours}:{mins:02d}"


class CompleteShiftTemplate(models.Model):
    _name = "planning.slot.template"
    _description = "Reusable Shift Template"
    _order = "sequence asc, start_time asc, id asc"

    _check_start_time_lower_bound = models.Constraint(
        "CHECK(start_time >= 0)",
        "Start hour cannot be negative.",
    )
    _check_start_time_upper_bound = models.Constraint(
        "CHECK(start_time < 24)",
        "Start hour must be strictly below 24.",
    )
    _check_end_time_lower_bound = models.Constraint(
        "CHECK(end_time >= 0)",
        "End hour cannot be negative.",
    )
    _check_end_time_upper_bound = models.Constraint(
        "CHECK(end_time < 24)",
        "End hour must be strictly below 24.",
    )
    _check_duration_days_positive = models.Constraint(
        "CHECK(duration_days > 0)",
        "Shift template span must cover at least one working day.",
    )

    active = fields.Boolean(default=True)
    name = fields.Char(string="Hours", compute="_eval_hours_label", store=True)
    sequence = fields.Integer(string="Sequence", index=True, default=10)
    role_id = fields.Many2one(comodel_name="planning.role", string="Role", ondelete="set null")
    start_time = fields.Float(string="Start Hour", default=8.0, required=True)
    end_time = fields.Float(string="End Hour", default=17.0, required=True)
    duration_days = fields.Integer(string="Span", default=1, required=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        compute="_eval_template_company",
        store=True,
        readonly=False,
        ondelete="set null",
    )

    @api.depends("start_time", "end_time")
    def _eval_hours_label(self):
        for tpl in self:
            tpl.name = f"{_format_float_hour(tpl.start_time)} - {_format_float_hour(tpl.end_time)}"

    @api.depends("role_id")
    def _eval_template_company(self):
        for tpl in self:
            if not tpl.company_id and self.env.context.get("default_company_id"):
                tpl.company_id = self.env.context["default_company_id"]

    @api.depends("start_time", "end_time", "duration_days", "role_id.name")
    def _compute_display_name(self):
        for tpl in self:
            s_txt = _format_float_hour(tpl.start_time, compact=True)
            e_txt = _format_float_hour(tpl.end_time, compact=True)
            parts = [f"{s_txt} - {e_txt}"]
            if tpl.duration_days and tpl.duration_days > 1:
                parts.append(_("(%s days)", tpl.duration_days))
            if tpl.role_id:
                parts.append(tpl.role_id.name)
            tpl.display_name = " ".join(parts)

    @api.constrains("start_time", "end_time", "duration_days")
    def _check_template_hours(self):
        for tpl in self:
            if not (0.0 <= tpl.start_time < 24.0) or not (0.0 <= tpl.end_time < 24.0):
                raise ValidationError(_("Template start and end hours must be between 0 and 24."))
            if tpl.duration_days <= 0:
                raise ValidationError(_("Working days span must be greater than zero."))
            if tpl.duration_days <= 1 and tpl.end_time < tpl.start_time:
                raise ValidationError(
                    _(
                        "End hour cannot precede start hour on a single-day shift template. "
                        "Increase Span to 2 days for overnight shifts."
                    )
                )

    @api.model
    def name_search(self, name="", domain=None, operator="ilike", limit=100):
        dom = list(domain or [])
        if name:
            dom = ["|", ("name", operator, name), ("role_id.name", operator, name)] + dom
        recs = self.search(dom, limit=limit)
        return [(r.id, r.display_name) for r in recs]
