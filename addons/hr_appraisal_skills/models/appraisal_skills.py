# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from datetime import timedelta

from odoo import Command, api, fields, models
from odoo.exceptions import ValidationError


def _select_active_skills(skill_records, today):
    """Filter individual skill lines to currently valid records (retaining latest expired cert)."""
    active = skill_records.browse()
    grouped: dict[int, object] = {}
    for row in skill_records:
        grouped.setdefault(row.skill_id.id, skill_records.browse())
        grouped[row.skill_id.id] |= row
    for rows in grouped.values():
        valid = rows.filtered(lambda r: not r.valid_to or r.valid_to >= today)
        if valid:
            active |= valid
        elif rows[:1].skill_type_id.is_certification:
            latest_end = max(rows.mapped("valid_to"))
            active |= rows.filtered(lambda r, end=latest_end: r.valid_to == end)
    return active


def _refresh_appraisal_skill_goal_metrics(env, employee_ids: set[int], skill_ids: set[int]) -> None:
    if not employee_ids or not skill_ids:
        return
    affected = (
        env["hr.appraisal.skill"]
        .sudo()
        .search(
            [("employee_id", "in", sorted(employee_ids)), ("skill_id", "in", sorted(skill_ids))]
        )
    )
    if affected:
        affected._compute_goal_ids()


def _find_recommended_goal_templates(env, employee, skill, current_progress: int):
    if not skill:
        return env["hr.appraisal.goal"]
    today = fields.Date.context_today(env.user)
    assigned_tpl_ids = set()
    if employee:
        assigned = (
            env["hr.appraisal.goal"]
            .sudo()
            .search(
                [
                    ("employee_ids", "in", [employee.id]),
                    ("template_goal_id", "!=", False),
                    ("active", "=", True),
                ]
            )
        )
        assigned_tpl_ids = set(assigned.mapped("template_goal_id").ids)
    candidates = (
        env["hr.appraisal.goal.skill"]
        .sudo()
        .search(
            [
                ("skill_id", "=", skill.id),
                ("goal_id.employee_ids", "=", False),
                ("goal_id.active", "=", True),
                "|",
                ("valid_to", "=", False),
                ("valid_to", ">=", today),
            ]
        )
    )
    matching_goals = env["hr.appraisal.goal"]
    for link in candidates:
        if link.goal_id.id in assigned_tpl_ids:
            continue
        if (link.skill_level_id.level_progress or 0) > (current_progress or 0):
            matching_goals |= link.goal_id
    return matching_goals


class CompleteAppraisalSkill(models.Model):
    _name = "hr.appraisal.skill"
    _inherit = "hr.individual.skill.mixin"
    _description = "Appraisal Skill Assessment"
    _rec_name = "skill_id"
    _order = "skill_type_id, skill_id, id"

    _goals_pct_bounds = models.Constraint(
        "CHECK(goals_completion_percentage >= 0 AND goals_completion_percentage <= 100)",
        "Goal completion percentage must stay between 0 and 100.",
    )
    _target_progress_bounds = models.Constraint(
        "CHECK(target_job_skill_progress >= 0 AND target_job_skill_progress <= 1)",
        "Target job skill progress must stay between 0 and 1.",
    )

    appraisal_id = fields.Many2one(
        comodel_name="hr.appraisal",
        string="Appraisal",
        required=True,
        index=True,
        ondelete="cascade",
    )
    employee_id = fields.Many2one(
        comodel_name="hr.employee",
        related="appraisal_id.employee_id",
        store=True,
        index=True,
        readonly=True,
    )
    skill_type_name = fields.Char(
        related="skill_type_id.name",
        string="Skill Type Name",
        readonly=True,
    )
    skill_level_id = fields.Many2one(
        comodel_name="hr.skill.level",
        compute="_compute_skill_level_id",
        domain="[('skill_type_id', '=', skill_type_id)]",
        store=True,
        readonly=False,
        required=False,
        index=True,
        ondelete="cascade",
    )
    level_progress = fields.Integer(
        string="Current",
        compute="_compute_appraisal_level_progress",
        related=None,
        store=True,
    )
    previous_skill_level_id = fields.Many2one(
        comodel_name="hr.skill.level",
        string="Previous Level",
        ondelete="set null",
    )
    justification = fields.Char(string="Justification")
    goal_ids = fields.Many2many(
        "hr.appraisal.goal",
        "hr_appraisal_skill_goal_rel",
        "appraisal_skill_id",
        "goal_id",
        string="Current Goals",
        compute="_compute_goal_ids",
        store=True,
    )
    goals_completion_percentage = fields.Float(
        string="Goal Completion (%)",
        compute="_compute_goal_ids",
        store=True,
    )
    number_of_recommended_goals = fields.Integer(
        string="Recommended Goal Count",
        compute="_compute_number_of_recommended_goals",
    )
    target_job_skill_progress = fields.Float(
        string="Job Target",
        compute="_compute_target_job_skill_progress",
        store=True,
    )

    def _linked_field_name(self):
        return "appraisal_id"

    def _get_passive_fields(self):
        return [
            "previous_skill_level_id",
            "justification",
            "target_job_skill_progress",
            "goal_ids",
            "goals_completion_percentage",
        ]

    @api.depends("skill_type_id")
    def _compute_skill_level_id(self):
        if self.env.context.get("skip_default_skill_level"):
            for row in self:
                if row.skill_level_id and row.skill_level_id.skill_type_id != row.skill_type_id:
                    row.skill_level_id = False
            return
        super()._compute_skill_level_id()

    @api.depends("skill_level_id", "skill_level_id.level_progress")
    def _compute_appraisal_level_progress(self):
        for row in self:
            row.level_progress = row.skill_level_id.level_progress if row.skill_level_id else 0

    @api.constrains("skill_id", "skill_type_id", "skill_level_id")
    def _check_skill_level(self):
        for row in self:
            if (
                row.skill_id
                and row.skill_type_id
                and row.skill_id.skill_type_id != row.skill_type_id
            ):
                raise ValidationError(
                    self.env._(
                        "Skill '%(skill)s' does not belong to skill type '%(stype)s'.",
                        skill=row.skill_id.display_name,
                        stype=row.skill_type_id.display_name,
                    )
                )
            if (
                row.skill_level_id
                and row.skill_type_id
                and row.skill_level_id.skill_type_id != row.skill_type_id
            ):
                raise ValidationError(
                    self.env._(
                        "Skill level '%(lvl)s' does not match skill type '%(stype)s'.",
                        lvl=row.skill_level_id.display_name,
                        stype=row.skill_type_id.display_name,
                    )
                )

    @api.depends("employee_id", "skill_id")
    def _compute_goal_ids(self):
        today = fields.Date.context_today(self)
        GoalSkill = self.env["hr.appraisal.goal.skill"].sudo()
        for row in self:
            if not row.employee_id or not row.skill_id:
                row.goal_ids = self.env["hr.appraisal.goal"]
                row.goals_completion_percentage = 0.0
                continue
            links = GoalSkill.search(
                [
                    ("skill_id", "=", row.skill_id.id),
                    ("goal_id.active", "=", True),
                    ("goal_id.child_ids", "=", False),
                    ("goal_id.employee_ids", "in", [row.employee_id.id]),
                    "|",
                    ("valid_to", "=", False),
                    ("valid_to", ">=", today),
                ]
            )
            goals = links.mapped("goal_id")
            row.goal_ids = goals
            if goals:
                done_count = len(goals.filtered(lambda g: g.progression == "100"))
                row.goals_completion_percentage = round((done_count / len(goals)) * 100.0, 2)
            else:
                row.goals_completion_percentage = 0.0

    @api.depends("employee_id", "skill_id", "level_progress")
    def _compute_number_of_recommended_goals(self) -> None:
        for row in self:
            row.number_of_recommended_goals = len(
                _find_recommended_goal_templates(
                    self.env, row.employee_id, row.skill_id, row.level_progress
                )
            )

    @api.depends(
        "skill_id",
        "appraisal_id.target_job_id",
        "appraisal_id.target_job_id.job_skill_ids.skill_id",
        "appraisal_id.target_job_id.job_skill_ids.skill_level_id.level_progress",
    )
    def _compute_target_job_skill_progress(self) -> None:
        today = fields.Date.context_today(self)
        for row in self:
            target_job = row.appraisal_id.sudo().target_job_id
            if not target_job or not row.skill_id:
                row.target_job_skill_progress = 0.0
                continue
            matched = target_job.job_skill_ids.filtered(
                lambda js, sid=row.skill_id.id: (
                    js.skill_id.id == sid and (not js.valid_to or js.valid_to >= today)
                )
            )[:1]
            pct = (matched.skill_level_id.level_progress or 0) / 100.0 if matched else 0.0
            row.target_job_skill_progress = max(0.0, min(1.0, pct))

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get("skip_default_skill_level"):
            for vals in vals_list:
                vals.setdefault("skill_level_id", False)
        return super().create(vals_list)

    def action_open_current_goals(self) -> dict:
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("hr_appraisal.action_hr_appraisal_goal")
        action["domain"] = [("id", "in", self.goal_ids.ids)]
        action["views"] = [
            (self.env.ref("hr_appraisal.view_hr_appraisal_goal_list").id, "list"),
            (self.env.ref("hr_appraisal.view_hr_appraisal_goal_kanban").id, "kanban"),
            (self.env.ref("hr_appraisal.view_hr_appraisal_goal_form").id, "form"),
        ]
        action["context"] = {
            "default_employee_ids": [Command.set([self.employee_id.id])]
            if self.employee_id
            else [],
        }
        return action

    def action_open_recommend_goals(self) -> dict:
        self.ensure_one()
        templates = _find_recommended_goal_templates(
            self.env, self.employee_id, self.skill_id, self.level_progress
        )
        action = self.env["ir.actions.actions"]._for_xml_id(
            "hr_appraisal.action_hr_appraisal_goal_library_modal"
        )
        action["domain"] = [("id", "in", templates.ids)]
        action["views"] = [
            (self.env.ref("hr_appraisal.view_hr_appraisal_goal_library_list").id, "list")
        ]
        action["target"] = "new"
        action["context"] = {
            "goal_is_template": True,
            "default_employee_ids": [Command.set([self.employee_id.id])]
            if self.employee_id
            else [],
        }
        return action


_GOAL_SKILL_MODEL = "hr.appraisal.goal.skill"
_APPRAISAL_GOAL_MODEL = "hr.appraisal.goal"


class CompleteAppraisalGoalSkill(models.Model):
    _name = _GOAL_SKILL_MODEL
    _inherit = "hr.individual.skill.mixin"
    _description = "Expected Skill for Appraisal Goal"
    _rec_name = "skill_id"

    goal_id = fields.Many2one(
        "hr.appraisal.goal",
        string="Goal",
        required=True,
        index=True,
        ondelete="cascade",
    )

    def _linked_field_name(self):
        return "goal_id"

    @api.depends("skill_id", "skill_level_id")
    def _compute_display_name(self):
        for row in self:
            if row.skill_id and row.skill_level_id:
                row.display_name = f"{row.skill_id.name}: {row.skill_level_id.name}"
            else:
                row.display_name = row.skill_id.name or ""

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        _refresh_appraisal_skill_goal_metrics(
            self.env,
            set(records.sudo().mapped("goal_id.employee_ids").ids),
            set(records.sudo().mapped("skill_id").ids),
        )
        return records

    def write(self, vals):
        emp_ids = set(self.sudo().mapped("goal_id.employee_ids").ids)
        skill_ids = set(self.sudo().mapped("skill_id").ids)
        res = super().write(vals)
        emp_ids.update(self.sudo().mapped("goal_id.employee_ids").ids)
        skill_ids.update(self.sudo().mapped("skill_id").ids)
        _refresh_appraisal_skill_goal_metrics(self.env, emp_ids, skill_ids)
        return res

    def unlink(self):
        emp_ids = set(self.sudo().mapped("goal_id.employee_ids").ids)
        skill_ids = set(self.sudo().mapped("skill_id").ids)
        res = super().unlink()
        _refresh_appraisal_skill_goal_metrics(self.env, emp_ids, skill_ids)
        return res


class HrAppraisalWithSkills(models.Model):
    _inherit = "hr.appraisal"

    target_job_id = fields.Many2one(
        comodel_name="hr.job",
        string="Target Job",
        check_company=True,
        ondelete="set null",
    )
    appraisal_skill_ids = fields.One2many(
        comodel_name="hr.appraisal.skill",
        inverse_name="appraisal_id",
        string="Skills",
        compute="_compute_appraisal_skill_ids",
        store=True,
        readonly=False,
    )
    current_appraisal_skill_ids = fields.One2many(
        comodel_name="hr.appraisal.skill",
        compute="_compute_current_appraisal_skill_ids",
        inverse="_inverse_current_appraisal_skill_ids",
        string="Current Skills",
    )

    @api.depends("target_job_id")
    def _compute_appraisal_skill_ids(self) -> None:
        today = fields.Date.context_today(self)
        for appraisal in self:
            if appraisal.state != "2_pending":
                continue
            target_skills = (
                appraisal.target_job_id.sudo().job_skill_ids.filtered(
                    lambda js: not js.valid_to or js.valid_to >= today
                )
                if appraisal.target_job_id
                else self.env["hr.job.skill"]
            )
            desired_ids = set(target_skills.mapped("skill_id").ids)
            stale_gaps = appraisal.appraisal_skill_ids.filtered(
                lambda row, keep=desired_ids: (
                    not row.skill_level_id
                    and not row.previous_skill_level_id
                    and row.skill_id.id not in keep
                )
            )
            cmds = [
                Command.delete(row.id) if row.id else Command.unlink(row.id) for row in stale_gaps
            ]
            present_ids = set(
                _select_active_skills(appraisal.appraisal_skill_ids - stale_gaps, today)
                .mapped("skill_id")
                .ids
            )
            for job_skill in target_skills:
                if job_skill.skill_id.id in present_ids:
                    continue
                present_ids.add(job_skill.skill_id.id)
                cmds.append(
                    Command.create(
                        {
                            "skill_type_id": job_skill.skill_type_id.id,
                            "skill_id": job_skill.skill_id.id,
                            "skill_level_id": False,
                            "valid_from": today,
                            "valid_to": False,
                            "target_job_skill_progress": (
                                job_skill.skill_level_id.level_progress or 0
                            )
                            / 100.0,
                        }
                    )
                )
            if cmds:
                appraisal.with_context(skip_default_skill_level=True).appraisal_skill_ids = cmds

    @api.depends(
        "appraisal_skill_ids", "appraisal_skill_ids.valid_to", "appraisal_skill_ids.skill_level_id"
    )
    def _compute_current_appraisal_skill_ids(self) -> None:
        today = fields.Date.context_today(self)
        for appraisal in self:
            appraisal.current_appraisal_skill_ids = _select_active_skills(
                appraisal.appraisal_skill_ids, today
            )

    def _inverse_current_appraisal_skill_ids(self):
        # Mutations arrive via ORM commands intercepted inside write().
        return

    def _get_transformed_commands(self, commands):
        """Normalize One2many edits from current_appraisal_skill_ids onto appraisal_skill_ids."""
        transformed = []
        for cmd in commands or []:
            op = cmd[0]
            if op in (Command.CREATE, Command.UPDATE, Command.DELETE, Command.UNLINK):
                transformed.append(cmd)
        return transformed

    def _copy_skills_when_confirmed(self) -> None:
        today = fields.Date.context_today(self)
        AppSkill = self.env["hr.appraisal.skill"].sudo().with_context(skip_default_skill_level=True)
        for appraisal in self.sudo():
            emp = appraisal.employee_id
            if not emp:
                continue
            existing_keys = {
                (r.skill_id.id, r.valid_from, r.valid_to) for r in appraisal.appraisal_skill_ids
            }
            active_emp_skills = _select_active_skills(emp.employee_skill_ids, today)
            to_create = []
            for es in active_emp_skills:
                key = (es.skill_id.id, es.valid_from, es.valid_to)
                if key in existing_keys:
                    continue
                existing_keys.add(key)
                to_create.append(
                    {
                        "appraisal_id": appraisal.id,
                        "skill_type_id": es.skill_type_id.id,
                        "skill_id": es.skill_id.id,
                        "skill_level_id": es.skill_level_id.id,
                        "previous_skill_level_id": es.skill_level_id.id,
                        "valid_from": es.valid_from or today,
                        "valid_to": es.valid_to,
                        "certificate_file": es.certificate_file,
                    }
                )
            if to_create:
                AppSkill.create(to_create)
            if appraisal.target_job_id:
                appraisal._sync_target_job_gap_skills()

    def _sync_target_job_gap_skills(self):
        today = fields.Date.context_today(self)
        AppSkill = self.env["hr.appraisal.skill"].sudo().with_context(skip_default_skill_level=True)
        for appraisal in self.sudo():
            if appraisal.state != "2_pending":
                continue
            target_skills = (
                appraisal.target_job_id.job_skill_ids.filtered(
                    lambda js: not js.valid_to or js.valid_to >= today
                )
                if appraisal.target_job_id
                else self.env["hr.job.skill"]
            )
            desired_ids = set(target_skills.mapped("skill_id").ids)
            stale = appraisal.appraisal_skill_ids.filtered(
                lambda r, keep=desired_ids: (
                    not r.skill_level_id
                    and not r.previous_skill_level_id
                    and r.skill_id.id not in keep
                )
            )
            if stale:
                stale.unlink()
            present_ids = set(
                _select_active_skills(appraisal.appraisal_skill_ids, today).mapped("skill_id").ids
            )
            additions = []
            for js in target_skills:
                if js.skill_id.id in present_ids:
                    continue
                present_ids.add(js.skill_id.id)
                additions.append(
                    {
                        "appraisal_id": appraisal.id,
                        "skill_type_id": js.skill_type_id.id,
                        "skill_id": js.skill_id.id,
                        "skill_level_id": False,
                        "valid_from": today,
                        "valid_to": False,
                    }
                )
            if additions:
                AppSkill.create(additions)
            appraisal.appraisal_skill_ids._compute_target_job_skill_progress()

    def _update_employee_skills_from_appraisal(self):
        today = fields.Date.context_today(self)
        yesterday = today - timedelta(days=1)
        EmpSkill = self.env["hr.employee.skill"].sudo()

        for appraisal in self.sudo():
            emp = appraisal.employee_id
            if not emp:
                continue
            active_app_skills = _select_active_skills(appraisal.appraisal_skill_ids, today)
            active_emp_skills = _select_active_skills(emp.employee_skill_ids, today)

            updated_entries = []
            added_entries = []
            removed_entries = []

            emp_regular = {
                es.skill_id.id: es
                for es in active_emp_skills
                if not es.skill_type_id.is_certification
            }
            app_regular_rated = {}
            app_certs = []
            for row in active_app_skills:
                if row.skill_type_id.is_certification:
                    if row.skill_level_id:
                        app_certs.append(row)
                elif row.skill_level_id:
                    app_regular_rated[row.skill_id.id] = row

            for sid, row in app_regular_rated.items():
                prev = emp_regular.get(sid)
                if not prev:
                    EmpSkill.create(
                        {
                            "employee_id": emp.id,
                            "skill_type_id": row.skill_type_id.id,
                            "skill_id": row.skill_id.id,
                            "skill_level_id": row.skill_level_id.id,
                            "valid_from": today,
                            "valid_to": False,
                        }
                    )
                    added_entries.append(
                        {
                            "skill": row.skill_id.name,
                            "new_level": row.skill_level_id.name,
                            "justification": row.justification or "",
                        }
                    )
                elif prev.skill_level_id != row.skill_level_id:
                    old_label = prev.skill_level_id.name
                    if not prev.valid_from or prev.valid_from >= today:
                        prev.unlink()
                    else:
                        prev.write({"valid_to": yesterday})
                    EmpSkill.create(
                        {
                            "employee_id": emp.id,
                            "skill_type_id": row.skill_type_id.id,
                            "skill_id": row.skill_id.id,
                            "skill_level_id": row.skill_level_id.id,
                            "valid_from": today,
                            "valid_to": False,
                        }
                    )
                    updated_entries.append(
                        {
                            "skill": row.skill_id.name,
                            "old_level": old_label,
                            "new_level": row.skill_level_id.name,
                            "justification": row.justification or "",
                        }
                    )

            kept_regular_ids = set(app_regular_rated)
            for sid, prev in emp_regular.items():
                if sid not in kept_regular_ids:
                    removed_entries.append(
                        {
                            "skill": prev.skill_id.name,
                            "old_level": prev.skill_level_id.name if prev.skill_level_id else "",
                        }
                    )
                    if not prev.valid_from or prev.valid_from >= today:
                        prev.unlink()
                    else:
                        prev.write({"valid_to": yesterday})

            existing_cert_keys = {
                (es.skill_id.id, es.skill_level_id.id, es.valid_from, es.valid_to)
                for es in active_emp_skills
                if es.skill_type_id.is_certification
            }
            for cert_row in app_certs:
                ckey = (
                    cert_row.skill_id.id,
                    cert_row.skill_level_id.id,
                    cert_row.valid_from,
                    cert_row.valid_to,
                )
                if ckey not in existing_cert_keys:
                    EmpSkill.create(
                        {
                            "employee_id": emp.id,
                            "skill_type_id": cert_row.skill_type_id.id,
                            "skill_id": cert_row.skill_id.id,
                            "skill_level_id": cert_row.skill_level_id.id,
                            "valid_from": cert_row.valid_from or today,
                            "valid_to": cert_row.valid_to,
                            "certificate_file": cert_row.certificate_file,
                        }
                    )
                    added_entries.append(
                        {
                            "skill": cert_row.skill_id.name,
                            "new_level": cert_row.skill_level_id.name,
                            "justification": cert_row.justification or "",
                        }
                    )

            if updated_entries or added_entries or removed_entries:
                appraisal.message_post_with_source(
                    "hr_appraisal_skills.appraisal_skills_update_template",
                    render_values={
                        "updated_entries": updated_entries,
                        "added_entries": added_entries,
                        "removed_entries": removed_entries,
                    },
                    subtype_xmlid="mail.mt_note",
                )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        started = records.filtered(lambda r: r.state == "2_pending")
        if started:
            started._copy_skills_when_confirmed()
        return records

    def write(self, vals):
        prepared = dict(vals)
        if "current_appraisal_skill_ids" in prepared:
            extra = self._get_transformed_commands(prepared.pop("current_appraisal_skill_ids"))
            existing_cmds = list(prepared.get("appraisal_skill_ids") or [])
            prepared["appraisal_skill_ids"] = existing_cmds + extra
        before_states = {rec.id: rec.state for rec in self}
        res = super().write(prepared)
        if "state" in prepared:
            newly_confirmed = self.filtered(
                lambda r: before_states.get(r.id) == "1_new" and r.state == "2_pending"
            )
            if newly_confirmed:
                newly_confirmed._copy_skills_when_confirmed()
            newly_done = self.filtered(
                lambda r: before_states.get(r.id) != "3_done" and r.state == "3_done"
            )
            if newly_done:
                newly_done._update_employee_skills_from_appraisal()
        if "target_job_id" in prepared:
            self.filtered(lambda r: r.state == "2_pending")._sync_target_job_gap_skills()
        return res


class CompleteAppraisalGoalWithSkills(models.Model):
    _inherit = _APPRAISAL_GOAL_MODEL

    goal_skill_ids = fields.One2many(_GOAL_SKILL_MODEL, "goal_id", string="Skills", copy=True)
    current_goal_skill_ids = fields.One2many(
        _GOAL_SKILL_MODEL,
        string="Expected Skills",
        compute="_compute_current_goal_skill_ids",
        inverse="_inverse_current_goal_skill_ids",
        search="_search_current_goal_skill_ids",
    )

    @api.depends("goal_skill_ids", "goal_skill_ids.valid_to")
    def _compute_current_goal_skill_ids(self) -> None:
        cutoff = fields.Date.context_today(self)
        for item in self:
            valid_links = item.goal_skill_ids.filtered(
                lambda gs, day=cutoff: not gs.valid_to or gs.valid_to >= day
            )
            item.current_goal_skill_ids = valid_links

    def _inverse_current_goal_skill_ids(self) -> None:
        return

    @api.model
    def _search_current_goal_skill_ids(self, operator: str, value) -> list[tuple]:
        today = fields.Date.context_today(self)
        base_dom = ["|", ("valid_to", "=", False), ("valid_to", ">=", today)]
        if isinstance(value, str):
            links = self.env["hr.appraisal.goal.skill"].search(
                base_dom + [("skill_id.name", operator, value)]
            )
            return [("id", "in", links.mapped("goal_id").ids)]
        if operator in ("in", "not in"):
            ids = value if isinstance(value, (list, tuple, set)) else [value]
            links = self.env["hr.appraisal.goal.skill"].search(base_dom + [("id", "in", list(ids))])
            op = "in" if operator == "in" else "not in"
            return [("id", op, links.mapped("goal_id").ids)]
        return [("goal_skill_ids", operator, value)]

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for raw_vals in vals_list:
            vals = dict(raw_vals)
            if "current_goal_skill_ids" in vals:
                cmds = list(vals.get("goal_skill_ids") or []) + list(
                    vals.pop("current_goal_skill_ids") or []
                )
                vals["goal_skill_ids"] = cmds
            prepared.append(vals)
        goals = super().create(prepared)
        _refresh_appraisal_skill_goal_metrics(
            self.env,
            set(goals.sudo().mapped("employee_ids").ids),
            set(goals.sudo().mapped("goal_skill_ids.skill_id").ids),
        )
        return goals

    def write(self, vals):
        prepared = dict(vals)
        if "current_goal_skill_ids" in prepared:
            cmds = list(prepared.get("goal_skill_ids") or []) + list(
                prepared.pop("current_goal_skill_ids") or []
            )
            prepared["goal_skill_ids"] = cmds
        emp_ids = set(self.sudo().mapped("employee_ids").ids)
        skill_ids = set(self.sudo().mapped("goal_skill_ids.skill_id").ids)
        res = super().write(prepared)
        if any(
            k in prepared
            for k in ("progression", "active", "employee_ids", "parent_id", "goal_skill_ids")
        ):
            emp_ids.update(self.sudo().mapped("employee_ids").ids)
            skill_ids.update(self.sudo().mapped("goal_skill_ids.skill_id").ids)
            _refresh_appraisal_skill_goal_metrics(self.env, emp_ids, skill_ids)
        return res

    def _clone_template_tree(self, template, employee, parent_goal, today, bucket):
        created_goal = super()._clone_template_tree(template, employee, parent_goal, today, bucket)
        GoalSkill = self.env["hr.appraisal.goal.skill"].sudo()
        src_skills = template.sudo().goal_skill_ids.filtered(
            lambda gs: not gs.valid_to or gs.valid_to >= today
        )
        for gs in src_skills:
            GoalSkill.create(
                {
                    "goal_id": created_goal.id,
                    "skill_type_id": gs.skill_type_id.id,
                    "skill_id": gs.skill_id.id,
                    "skill_level_id": gs.skill_level_id.id,
                    "valid_from": today,
                    "valid_to": gs.valid_to,
                }
            )
        return created_goal
