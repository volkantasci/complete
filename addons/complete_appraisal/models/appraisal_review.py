# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import json
import re
from typing import Any

from markupsafe import Markup, escape
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import html2plaintext

SYNTHESIS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "summary": {"type": "string"},
        "growth_actions": {"type": "string"},
    },
    "required": ["summary", "growth_actions"],
}

SYNTHESIS_SYSTEM_PROMPT = (
    "You are an experienced HR people-partner assisting with performance reviews. "
    "Synthesize the employee goals, self-assessment, and manager feedback into a balanced, "
    "constructive summary and concrete growth action plan. Respond ONLY with valid JSON "
    "matching the requested schema in the same language as the appraisal notes."
)


def _parse_json_response(content: str) -> dict[str, Any]:
    text = (content or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text).strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return {"summary": text, "growth_actions": ""}
    return parsed if isinstance(parsed, dict) else {"summary": text, "growth_actions": ""}


class CompleteAppraisalReview(models.Model):
    _name = "complete.appraisal.review"
    _description = "Employee Performance Appraisal"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "scheduled_date desc, id desc"
    _rec_name = "display_label"

    reference = fields.Char(
        string="Reference",
        required=True,
        readonly=True,
        copy=False,
        default="/",
    )
    display_label = fields.Char(compute="_compute_display_label", store=True)
    employee_id = fields.Many2one(
        comodel_name="hr.employee",
        string="Employee",
        required=True,
        tracking=True,
    )
    manager_id = fields.Many2one(
        comodel_name="hr.employee",
        string="Reviewer / Manager",
        compute="_compute_manager_id",
        store=True,
        readonly=False,
        tracking=True,
    )
    department_id = fields.Many2one(
        comodel_name="hr.department",
        related="employee_id.department_id",
        store=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        default=lambda self: self.env.company,
        required=True,
    )
    review_period = fields.Char(
        string="Review Cycle",
        required=True,
        default=lambda self: str(fields.Date.today().year),
        tracking=True,
    )
    scheduled_date = fields.Date(
        string="Target Review Date",
        default=fields.Date.context_today,
        required=True,
        tracking=True,
    )
    completed_date = fields.Date(string="Completed On", readonly=True, copy=False)
    review_state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("in_progress", "In Review"),
            ("completed", "Completed"),
            ("cancelled", "Cancelled"),
        ],
        default="draft",
        required=True,
        readonly=True,
        tracking=True,
        copy=False,
    )
    rating_id = fields.Many2one(
        comodel_name="complete.appraisal.scale",
        string="Final Rating",
        tracking=True,
    )
    employee_self_notes = fields.Html(string="Employee Self-Assessment")
    manager_notes = fields.Html(string="Manager Evaluation")
    development_plan = fields.Html(string="Development Plan")
    goal_ids = fields.One2many(
        comodel_name="complete.appraisal.goal",
        inverse_name="review_id",
        string="Goals",
    )
    weighted_goal_score = fields.Float(
        string="Goal Achievement (%)",
        compute="_compute_weighted_goal_score",
        store=True,
    )
    ai_synthesis = fields.Text(string="AI Review Summary", copy=False)
    ai_growth_actions = fields.Text(string="AI Growth Plan", copy=False)
    ai_last_generated_at = fields.Datetime(
        string="Last AI Synthesis", copy=False, readonly=True
    )

    @api.depends("reference", "employee_id.name", "review_period")
    def _compute_display_label(self):
        for rec in self:
            emp = rec.employee_id.name or ""
            rec.display_label = f"[{rec.reference}] {emp} ({rec.review_period})"

    @api.depends("employee_id")
    def _compute_manager_id(self):
        for rec in self:
            if not rec.manager_id and rec.employee_id.parent_id:
                rec.manager_id = rec.employee_id.parent_id

    @api.depends("goal_ids.weight_pct", "goal_ids.progress_pct")
    def _compute_weighted_goal_score(self):
        for rec in self:
            total_weight = sum(rec.goal_ids.mapped("weight_pct"))
            if total_weight <= 0:
                rec.weighted_goal_score = 0.0
            else:
                weighted = sum(g.weight_pct * g.progress_pct for g in rec.goal_ids)
                rec.weighted_goal_score = round(weighted / total_weight, 2)

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env["ir.sequence"]
        for vals in vals_list:
            if vals.get("reference", "/") == "/":
                vals["reference"] = seq.next_by_code("complete.appraisal.review") or "APRSL/NEW"
        return super().create(vals_list)

    def action_launch(self):
        for rec in self:
            if rec.review_state != "draft":
                raise UserError(self.env._("Only draft appraisals can be launched."))
            rec.review_state = "in_progress"
            rec.message_post(body=self.env._("Performance appraisal cycle started."))
        return True

    def action_complete(self):
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.review_state != "in_progress":
                raise UserError(self.env._("Only in-progress appraisals can be completed."))
            if not rec.rating_id:
                raise UserError(self.env._("Assign a Final Rating before completing the review."))
            rec.write({"review_state": "completed", "completed_date": today})
            rec.message_post(
                body=self.env._(
                    "Appraisal completed with rating '%(rating)s' "
                    "(Goal achievement: %(score).1f%%).",
                    rating=rec.rating_id.name,
                    score=rec.weighted_goal_score,
                )
            )
        return True

    def action_cancel(self):
        for rec in self:
            if rec.review_state == "completed":
                raise UserError(self.env._("Completed appraisals cannot be cancelled."))
            rec.review_state = "cancelled"
        return True

    def action_reopen(self):
        for rec in self:
            if rec.review_state != "cancelled":
                raise UserError(self.env._("Only cancelled appraisals can be reopened."))
            rec.review_state = "draft"
        return True

    def _build_ai_synthesis_prompt(self) -> str:
        self.ensure_one()
        lines = [
            f"Employee: {self.employee_id.name} | Cycle: {self.review_period}",
            (
                f"Department: {self.department_id.name or '-'} | "
                f"Goal Score: {self.weighted_goal_score}%"
            ),
            f"Rating: {self.rating_id.name or 'Pending'}",
            "",
            "Goals:",
        ]
        for goal in self.goal_ids:
            lines.append(
                f"- {goal.title} (weight={goal.weight_pct}%, progress={goal.progress_pct}%, "
                f"state={goal.goal_state})"
            )
        lines.extend(
            [
                "",
                "Employee Self-Assessment:",
                html2plaintext(self.employee_self_notes or "").strip() or "(empty)",
                "",
                "Manager Evaluation:",
                html2plaintext(self.manager_notes or "").strip() or "(empty)",
            ]
        )
        return "\n".join(lines)

    def action_ai_synthesize(self):
        """Generate balanced AI performance review synthesis and growth plan."""
        gateway = self.env["complete.ai.gateway"]
        for rec in self:
            result = gateway.olg_chat(
                prompt=rec._build_ai_synthesis_prompt(),
                system_prompt=SYNTHESIS_SYSTEM_PROMPT,
                schema=SYNTHESIS_SCHEMA,
                res_model=rec._name,
                res_id=rec.id,
            )
            data = _parse_json_response(result.get("content") or "")
            summary = str(data.get("summary") or "").strip()
            growth = str(data.get("growth_actions") or "").strip()
            rec.write(
                {
                    "ai_synthesis": summary,
                    "ai_growth_actions": growth,
                    "ai_last_generated_at": fields.Datetime.now(),
                }
            )
            rec.message_post(
                body=Markup("<p><strong>%s</strong><br/>%s</p>")
                % (escape(self.env._("AI Appraisal Synthesis")), escape(summary)),
                subtype_xmlid="mail.mt_note",
            )
        return True


class CompleteAppraisalGoal(models.Model):
    _name = "complete.appraisal.goal"
    _description = "Performance Appraisal Goal"
    _order = "id"

    review_id = fields.Many2one(
        comodel_name="complete.appraisal.review",
        required=True,
        ondelete="cascade",
    )
    employee_id = fields.Many2one(
        comodel_name="hr.employee",
        related="review_id.employee_id",
        store=True,
    )
    title = fields.Char(string="Objective", required=True)
    target_date = fields.Date(string="Due Date")
    weight_pct = fields.Float(string="Weight (%)", default=25.0)
    progress_pct = fields.Float(string="Completion (%)", default=0.0)
    goal_state = fields.Selection(
        selection=[
            ("open", "In Progress"),
            ("achieved", "Achieved"),
            ("missed", "Not Met"),
        ],
        default="open",
        required=True,
    )
    notes = fields.Text()

    @api.constrains("weight_pct", "progress_pct")
    def _check_percentages(self):
        for goal in self:
            if goal.weight_pct < 0 or goal.weight_pct > 100:
                raise ValidationError(self.env._("Goal weight must be between 0 and 100."))
            if goal.progress_pct < 0 or goal.progress_pct > 100:
                raise ValidationError(self.env._("Goal completion must be between 0 and 100."))
