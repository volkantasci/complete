# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class SurveySurveyEsg(models.Model):
    _inherit = "survey.survey"

    esg_metric_ids = fields.Many2many(
        "esg.metric",
        string="ESG Metrics",
        compute="_compute_esg_metric_ids",
    )

    @api.depends("question_and_page_ids")
    def _compute_esg_metric_ids(self):
        Link = self.env["esg.metric.to.survey.question"].sudo()
        for survey in self:
            question_ids = survey.question_and_page_ids.ids
            links = Link.search([("question_id", "in", question_ids)])
            survey.esg_metric_ids = links.mapped("metric_id")


class SurveyUserInputEsg(models.Model):
    _inherit = "survey.user_input"

    esg_metric_ids = fields.Many2many(
        "esg.metric",
        string="ESG Metrics",
        compute="_compute_esg_metric_ids",
    )

    @api.depends("user_input_line_ids.question_id")
    def _compute_esg_metric_ids(self):
        Link = self.env["esg.metric.to.survey.question"].sudo()
        for user_input in self:
            question_ids = user_input.user_input_line_ids.mapped("question_id").ids
            links = Link.search([("question_id", "in", question_ids)])
            user_input.esg_metric_ids = links.mapped("metric_id")

    @api.model_create_multi
    def create(self, vals_list):
        inputs = super().create(list(vals_list))
        inputs._esg_recompute_metrics()
        return inputs

    def write(self, vals):
        result = super().write(vals)
        if "state" in vals:
            self._esg_recompute_metrics()
        return result

    def _esg_recompute_metrics(self):
        metrics = self.env["esg.metric"]
        for user_input in self.sudo():
            question_ids = user_input.user_input_line_ids.mapped("question_id").ids
            survey_questions = user_input.survey_id.question_and_page_ids.ids
            links = self.env["esg.metric.to.survey.question"].sudo().search(
                [("question_id", "in", list(set(question_ids) | set(survey_questions)))]
            )
            metrics |= links.mapped("metric_id")
        if metrics:
            metrics._recompute_stakeholder_scores()


class SurveyUserInputLineEsg(models.Model):
    _inherit = "survey.user_input.line"

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._esg_recompute_metrics()
        return lines

    def write(self, vals):
        result = super().write(vals)
        self._esg_recompute_metrics()
        return result

    def unlink(self):
        metrics = self._esg_related_metrics()
        result = super().unlink()
        metrics._recompute_stakeholder_scores()
        return result

    def _esg_related_metrics(self):
        question_ids = self.mapped("question_id").ids
        if not question_ids:
            return self.env["esg.metric"]
        links = self.env["esg.metric.to.survey.question"].sudo().search(
            [("question_id", "in", question_ids)]
        )
        return links.mapped("metric_id")

    def _esg_recompute_metrics(self):
        metrics = self._esg_related_metrics()
        if metrics:
            metrics._recompute_stakeholder_scores()
