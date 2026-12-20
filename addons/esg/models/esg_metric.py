# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import UserError


class EsgMetricToSurveyQuestion(models.Model,):
    _name = "esg.metric.to.survey.question"
    _description = "ESG Metric Survey Question Link"
    _table = "esg_metric_to_survey_question_rel"

    metric_id = fields.Many2one(
        "esg.metric", string="Metric", required=True, ondelete="cascade", index=True
    )
    question_id = fields.Many2one(
        "survey.question", string="Question", required=True, ondelete="cascade", index=True
    )
    metric_score_type = fields.Selection(
        selection=[("impact", "Impact"), ("financial", "Financial")],
        string="Score Type",
        required=True,
        default="impact",
    )

    _unique_metric_question = models.Constraint(
        "unique(metric_id, question_id)",
        "A survey question can only be linked once to a metric.",
    )


class EsgMetric(models.Model,):
    _name = "esg.metric"
    _description = "CSRD Double Materiality Metric"
    _inherit = ["mail.thread"]
    _order = "priority desc, id desc"

    name = fields.Char(string="Metric", required=True, tracking=True)
    active = fields.Boolean(default=True)
    status = fields.Selection(
        selection=[("actual", "Actual"), ("potential", "Potential")],
        string="Status",
        default="actual",
        required=True,
        tracking=True,
    )
    priority = fields.Selection(
        selection=[
            ("0", "None"),
            ("1", "Low"),
            ("2", "High"),
            ("3", "Very High"),
        ],
        string="Priority",
        compute="_compute_priority",
        store=True,
        readonly=True,
    )
    esrs_id = fields.Many2one("esg.esrs", string="ESRS Requirement", required=True, tracking=True)
    category = fields.Selection(related="esrs_id.category", store=True, readonly=True)
    esrs_section = fields.Char(related="esrs_id.section", store=True, readonly=True)
    esrs_code = fields.Char(related="esrs_id.code", store=True, readonly=True)
    type = fields.Selection(
        selection=[
            ("positive_impact", "Positive Impact"),
            ("negative_impact", "Negative Impact"),
            ("risk", "Risk"),
            ("opportunity", "Opportunity"),
        ],
        string="Type",
        required=True,
        default="negative_impact",
    )
    company_id = fields.Many2one(
        "res.company", string="Company", required=True, default=lambda self: self.env.company
    )
    tag_ids = fields.Many2many(
        "esg.tag",
        relation="esg_metric_tag_rel",
        column1="metric_id",
        column2="tag_id",
        string="Tags",
    )
    date_start = fields.Date(string="Reporting Period Start")
    date_end = fields.Date(string="Reporting Period End")
    materiality_type = (fields.Selection(
        selection=[
            ("non_material", "Non-Material"),
            ("financial", "Financial Material"),
            ("impact", "Impact Material"),
            ("double", "Double Material"),
        ],
        string="Materiality",
        compute="_compute_materiality_type",
        store=True,
        readonly=True,
    ))
    materiality_type_color = fields.Char(
        string="Materiality Color", compute="_compute_materiality_type_color"
    )
    gap_analysis = (fields.Selection(
        selection=[("available", "Available"), ("missing", "Missing")],
        string="Gap Analysis",
        default="available",
        tracking=True,
    ))
    justification = fields.Text(string="Justification")
    notes = fields.Html(string="Notes")
    attachment_ids = fields.Many2many(
        "ir.attachment", string="Attachments", compute="_compute_attachment_ids"
    )
    action_ids = fields.One2many("esg.action", "metric_id", string="Related Actions")
    action_count = fields.Integer(string="Actions", compute="_compute_action_counts")
    reached_action_count = fields.Integer(
        string="Reached Actions", compute="_compute_action_counts"
    )
    impact_severity_score = fields.Float(
        string="Impact Severity",
        compute="_compute_severity_scores",
        store=True,
        digits=(16, 2),
    )
    display_impact_severity_score = fields.Float(
        string="Impact Severity Display", compute="_compute_display_scores"
    )
    scale_value = fields.Integer(string="Scale")
    scope_value = fields.Integer(string="Scope")
    remediability_value = fields.Integer(string="Remediability")
    financial_severity_score = fields.Float(
        string="Financial Severity",
        compute="_compute_severity_scores",
        store=True,
        digits=(16, 2),
    )
    display_financial_severity_score = fields.Float(
        string="Financial Severity Display", compute="_compute_display_scores"
    )
    financial_impacts_value = fields.Integer(string="Financial Impacts")
    likelihood_value = fields.Integer(string="Likelihood")
    stakeholder_impact_severity_score = fields.Float(
        string="Stakeholder Impact Severity",
        compute="_compute_stakeholder_scores",
        store=True,
        readonly=False,
        digits=(16, 2),
    )
    stakeholder_financial_severity_score = fields.Float(
        string="Stakeholder Financial Severity",
        compute="_compute_stakeholder_scores",
        store=True,
        readonly=False,
        digits=(16, 2),
    )
    is_stakeholder_impact_score_manually_edited = fields.Boolean(
        string="Manual Stakeholder Impact Score", default=False, copy=False
    )
    is_stakeholder_financial_score_manually_edited = fields.Boolean(
        string="Manual Stakeholder Financial Score", default=False, copy=False
    )
    has_significant_impact_score_gap = fields.Boolean(
        string="Significant Impact Score Gap", compute="_compute_score_gaps"
    )
    has_significant_financial_score_gap = fields.Boolean(
        string="Significant Financial Score Gap", compute="_compute_score_gaps"
    )
    score_gap_warning_message = fields.Char(
        string="Score Gap Warning", compute="_compute_score_gaps"
    )
    survey_ids = fields.Many2many(
        "survey.survey", string="Stakeholder Surveys", compute="_compute_survey_statistics"
    )
    survey_answer_count = fields.Integer(
        string="Survey Answers", compute="_compute_survey_statistics"
    )
    survey_answer_done_count = fields.Integer(
        string="Completed Surveys", compute="_compute_survey_statistics"
    )
    metric_to_survey_question_ids = fields.One2many(
        "esg.metric.to.survey.question", "metric_id", string="Survey Question Links"
    )

    @api.model_create_multi
    def create(self, vals_list):
        metrics = super().create(vals_list)
        return metrics

    def write(self, vals):
        vals = dict(vals)
        if not self.env.context.get("esg_recomputing_stakeholder_scores"):
            if (
                "stakeholder_impact_severity_score" in vals
                and "is_stakeholder_impact_score_manually_edited" not in vals
            ):
                vals["is_stakeholder_impact_score_manually_edited"] = True
            if (
                "stakeholder_financial_severity_score" in vals
                and "is_stakeholder_financial_score_manually_edited" not in vals
            ):
                vals["is_stakeholder_financial_score_manually_edited"] = True
        return super().write(vals)

    @api.depends("materiality_type", "gap_analysis")
    def _compute_priority(self):
        for metric in self:
            materiality = metric.materiality_type
            gap = metric.gap_analysis
            if materiality == "non_material" or not materiality:
                metric.priority = "0"
            elif materiality == "double":
                metric.priority = "3" if gap == "missing" else "2"
            else:
                metric.priority = "2" if gap == "missing" else "1"

    @api.depends(
        "type",
        "status",
        "scale_value",
        "scope_value",
        "remediability_value",
        "financial_impacts_value",
        "likelihood_value",
    )
    def _compute_severity_scores(self):
        for metric in self:
            impact_parts = []
            if metric.scale_value:
                impact_parts.append(float(metric.scale_value))
            if metric.scope_value:
                impact_parts.append(float(metric.scope_value))
            if metric.type not in ("positive_impact", "opportunity") and metric.remediability_value:
                impact_parts.append(float(metric.remediability_value))
            if metric.status != "actual" and metric.likelihood_value:
                impact_parts.append(float(metric.likelihood_value))
            metric.impact_severity_score = (
                sum(impact_parts) / len(impact_parts) if impact_parts else 0.0
            )
            financial_parts = []
            if metric.financial_impacts_value:
                financial_parts.append(float(metric.financial_impacts_value))
            if metric.status != "actual" and metric.likelihood_value:
                financial_parts.append(float(metric.likelihood_value))
            metric.financial_severity_score = (
                sum(financial_parts) / len(financial_parts) if financial_parts else 0.0
            )

    @api.depends("impact_severity_score", "financial_severity_score")
    def _compute_display_scores(self):
        for metric in self:
            metric.display_impact_severity_score = round(metric.impact_severity_score or 0.0, 2)
            metric.display_financial_severity_score = round(
                metric.financial_severity_score or 0.0, 2
            )

    @api.depends("impact_severity_score", "financial_severity_score")
    def _compute_materiality_type(self,):
        for metric in self:
            impact = (metric.impact_severity_score or 0.0) >= 3.0
            financial = (metric.financial_severity_score or 0.0) >= 3.0
            if impact and financial:
                metric.materiality_type = "double"
            elif impact:
                metric.materiality_type = "impact"
            elif financial:
                metric.materiality_type = "financial"
            else:
                metric.materiality_type = "non_material"

    @api.depends("materiality_type")
    def _compute_materiality_type_color(self,):
        colors = {
            "double": "danger",
            "impact": "warning",
            "financial": "info",
            "non_material": "secondary",
        }
        for metric in self:
            metric.materiality_type_color = colors.get(metric.materiality_type, "secondary")

    @api.depends("action_ids", "action_ids.is_reached")
    def _compute_action_counts(self):
        for metric in self:
            metric.action_count = len(metric.action_ids)
            metric.reached_action_count = len(metric.action_ids.filtered("is_reached"))

    def _compute_attachment_ids(self):
        attachments = self.env["ir.attachment"].sudo()
        for metric in self:
            metric.attachment_ids = attachments.search(
                [
                    ("res_model", "=", self._name),
                    ("res_id", "=", metric.id),
                ]
            )

    def _get_stakeholder_average(self, score_type):
        self.ensure_one()
        links = self.env["esg.metric.to.survey.question"].sudo().search(
            [("metric_id", "=", self.id), ("metric_score_type", "=", score_type)]
        )
        question_ids = links.mapped("question_id").ids
        if not question_ids:
            return None
        lines = (
            self.env["survey.user_input.line"]
            .sudo()
            .search(
                [
                    ("question_id", "in", question_ids),
                    ("user_input_id.state", "=", "done"),
                    ("skipped", "=", False),
                ]
            )
        )
        values = []
        for line in lines:
            if line.answer_type == "scale":
                value = line.value_scale
            elif line.answer_type == "numerical_box":
                value = line.value_numerical_box
            else:
                value = line.value_numerical_box or line.value_scale
            if value:
                values.append(float(value))
        if not values:
            return None
        return round(sum(values) / len(values), 2)

    @api.depends("metric_to_survey_question_ids")
    def _compute_stakeholder_scores(self):
        for metric in self:
            if not metric.is_stakeholder_impact_score_manually_edited:
                average = metric._get_stakeholder_average("impact")
                metric.stakeholder_impact_severity_score = average if average is not None else 0.0
            else:
                metric.stakeholder_impact_severity_score = (
                    metric.stakeholder_impact_severity_score or 0.0
                )
            if not metric.is_stakeholder_financial_score_manually_edited:
                average = metric._get_stakeholder_average("financial")
                metric.stakeholder_financial_severity_score = (
                    average if average is not None else 0.0
                )
            else:
                metric.stakeholder_financial_severity_score = (
                    metric.stakeholder_financial_severity_score or 0.0
                )

    def _recompute_stakeholder_scores(self):
        for metric in self:
            vals = {}
            if not metric.is_stakeholder_impact_score_manually_edited:
                average = metric._get_stakeholder_average("impact")
                expected = average if average is not None else 0.0
                if metric.stakeholder_impact_severity_score != expected:
                    vals["stakeholder_impact_severity_score"] = expected
            if not metric.is_stakeholder_financial_score_manually_edited:
                average = metric._get_stakeholder_average("financial")
                expected = average if average is not None else 0.0
                if metric.stakeholder_financial_severity_score != expected:
                    vals["stakeholder_financial_severity_score"] = expected
            if vals:
                metric.with_context(esg_recomputing_stakeholder_scores=True).write(vals)

    @api.depends(
        "impact_severity_score",
        "financial_severity_score",
        "stakeholder_impact_severity_score",
        "stakeholder_financial_severity_score",
    )
    def _compute_score_gaps(self):
        for metric in self:
            impact_gap = False
            financial_gap = False
            if metric.impact_severity_score and metric.stakeholder_impact_severity_score:
                impact_gap = (
                    abs(metric.impact_severity_score - metric.stakeholder_impact_severity_score)
                    > 2.0
                )
            if metric.financial_severity_score and metric.stakeholder_financial_severity_score:
                financial_gap = (
                    abs(
                        metric.financial_severity_score
                        - metric.stakeholder_financial_severity_score
                    )
                    > 2.0
                )
            metric.has_significant_impact_score_gap = impact_gap
            metric.has_significant_financial_score_gap = financial_gap
            if impact_gap or financial_gap:
                metric.score_gap_warning_message = (self.env._(
                    "Internal and stakeholder severity scores diverge by more than 2 points. "
                    "Review the assessment with the stakeholders."
                ))
            else:
                metric.score_gap_warning_message = bool(impact_gap or financial_gap)

    @api.depends("metric_to_survey_question_ids.question_id.survey_id")
    def _compute_survey_statistics(self):
        for metric in self:
            questions = metric.metric_to_survey_question_ids.mapped("question_id")
            surveys = questions.mapped("survey_id")
            metric.survey_ids = surveys
            metric.survey_answer_count = sum(surveys.mapped("answer_count"))
            metric.survey_answer_done_count = sum(surveys.mapped("answer_done_count"))

    def action_view_esg_actions(self,):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Actions"),
            "res_model": "esg.action",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("metric_id", "=", self.id)],
        }

    def action_open_impact_severity_score(self,):
        self.ensure_one()
        view = self.env.ref("esg.esg_metric_impact_severity_view_form")
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Impact Severity"),
            "res_model": "esg.metric",
            "res_id": self.id,
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "new",
        }

    def action_save_impact_scores(self,):
        self.ensure_one()
        self._compute_severity_scores()
        return {"type": "ir.actions.act_window_close"}

    def action_open_financial_severity_score(self,):
        self.ensure_one()
        view = self.env.ref("esg.esg_metric_financial_severity_view_form")
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Financial Severity"),
            "res_model": "esg.metric",
            "res_id": self.id,
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "new",
        }

    def action_save_financial_scores(self,):
        self.ensure_one()
        self._compute_severity_scores()
        return {"type": "ir.actions.act_window_close"}

    def action_ask_stakeholder_review(self,):
        if not (
            self.env.user.has_group("esg.esg_group_manager")
            and self.env.user.has_group("survey.group_survey_user")
        ):
            raise UserError(
                self.env._(
                    "Stakeholder reviews require both ESG Administrator and Survey User access."
                )
            )
        metrics = self
        if not metrics and self.env.context.get("active_model") == "esg.metric":
            metrics = self.browse(self.env.context.get("active_ids") or [])
        template = self.env.ref("esg.esg_metric_survey_mail_template", raise_if_not_found=False)
        survey_template = self.env.ref("esg.esg_metric_survey_template", raise_if_not_found=False)
        view = self.env.ref("esg.esg_metric_ask_feedback_form_view", raise_if_not_found=False)
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Stakeholder Review"),
            "res_model": "esg.metric.ask.feedback",
            "view_mode": "form",
            "views": [(view.id if view else False, "form")],
            "target": "new",
            "context": {
                "default_metric_ids": [(6, 0, metrics.ids)],
                "default_template_id": template.id if template else False,
                "default_survey_template_id": survey_template.id if survey_template else False,
            },
        }

    def action_open_metric_survey_input_lines(self,):
        self.ensure_one()
        questions = self.metric_to_survey_question_ids.mapped("question_id")
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Stakeholder Survey Answers"),
            "res_model": "survey.user_input.line",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("question_id", "in", questions.ids)],
        }

    def action_apply_stakeholder_impact_score(self,):
        for metric in self:
            average = metric._get_stakeholder_average("impact")
            if average is not None:
                metric.with_context(esg_recomputing_stakeholder_scores=True).write(
                    {
                        "stakeholder_impact_severity_score": average,
                        "is_stakeholder_impact_score_manually_edited": False,
                    }
                )
        return True

    def action_apply_stakeholder_financial_score(self,):
        for metric in self:
            average = metric._get_stakeholder_average("financial")
            if average is not None:
                metric.with_context(esg_recomputing_stakeholder_scores=True).write(
                    {
                        "stakeholder_financial_severity_score": average,
                        "is_stakeholder_financial_score_manually_edited": False,
                    }
                )
        return True
