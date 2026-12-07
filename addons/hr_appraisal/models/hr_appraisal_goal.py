# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import math
from random import randint

from dateutil.relativedelta import relativedelta
from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError

GOAL_STEPS: list[tuple[str, str]] = [
    ("000", "0%"),
    ("025", "25%"),
    ("050", "50%"),
    ("075", "75%"),
    ("100", "100%"),
]


class CompleteAppraisalGoalTag(models.Model):
    _name = "hr.appraisal.goal.tag"
    _description = "Appraisal Goal Tag"
    _order = "name"

    name = fields.Char("Tag Name", required=True, translate=True)
    color = fields.Integer("Color", default=lambda self: randint(1, 11))

    _unique_goal_tag_name = models.Constraint(
        "UNIQUE(name)",
        "A goal tag with this name already exists.",
    )

    @api.model
    def name_create(self, name: str) -> tuple[int, str]:
        cleaned = (name or "").strip()
        existing = self.search([("name", "=ilike", cleaned)], limit=1)
        if existing:
            return existing.id, existing.display_name
        return super().name_create(cleaned)


class CompleteAppraisalGoal(models.Model):
    _name = "hr.appraisal.goal"
    _description = "Appraisal Goal"
    _inherit = ["hr.mixin", "mail.thread", "mail.activity.mixin"]
    _parent_name = "parent_id"
    _parent_store = True
    _order = "deadline asc, id desc"

    def _default_goal_employees(self) -> models.Model:
        if self.env.context.get("goal_is_template"):
            return self.env["hr.employee"]
        emp = self.env.user.employee_ids.filtered(
            lambda e: e.company_id == self.env.company
        )[:1]
        return emp or self.env.user.employee_id

    name = fields.Char("Goal", required=True)
    active = fields.Boolean("Active", default=True)
    employee_ids = fields.Many2many(
        "hr.employee",
        "hr_appraisal_goal_hr_employee_rel",
        "hr_appraisal_goal_id",
        "hr_employee_id",
        string="Employee",
        default=_default_goal_employees,
        tracking=True,
    )
    employee_autocomplete_ids = fields.Many2many(
        "hr.employee",
        compute="_eval_selectable_employees",
        string="Selectable Employees",
    )
    company_id = fields.Many2one(
        "res.company",
        "Company",
        compute="_sync_goal_org_links",
        store=True,
        index=True,
    )
    manager_ids = fields.Many2many(
        "hr.employee",
        "hr_appraisal_goal_hr_employee_manager_rel",
        "hr_appraisal_goal_id",
        "hr_employee_id",
        string="Manager",
        compute="_sync_goal_managers",
        store=True,
        readonly=False,
        tracking=True,
    )
    department_ids = fields.Many2many(
        "hr.department",
        string="Departments",
        compute="_sync_goal_org_links",
        store=True,
    )
    job_ids = fields.Many2many(
        "hr.job",
        string="Job Position",
        compute="_sync_goal_org_links",
        store=True,
        groups="hr.group_hr_user",
    )
    progression = fields.Selection(
        GOAL_STEPS,
        "Progress",
        required=True,
        copy=False,
        default="000",
        compute="_rollup_parent_progression",
        store=True,
        readonly=False,
        recursive=True,
    )
    children_progression = fields.Float(
        "Fractional Progress",
        compute="_eval_recursive_fraction",
        recursive=True,
    )
    progression_display = fields.Char(
        "Progress Label",
        compute="_format_progress_display",
        store=True,
        tracking=True,
        recursive=True,
    )
    description = fields.Html("Description")
    deadline = fields.Date("Deadline", tracking=True)
    is_manager = fields.Boolean(
        "Is Manager", compute="_eval_goal_manager_flag", search="_search_goal_manager_flag"
    )
    has_edit_right = fields.Boolean("Can Edit", compute="_eval_edit_permission")
    tag_ids = fields.Many2many("hr.appraisal.goal.tag", string="Tags")
    template_goal_id = fields.Many2one(
        "hr.appraisal.goal", "Source Template", ondelete="set null"
    )
    parent_path = fields.Char(index=True)
    parent_id = fields.Many2one(
        "hr.appraisal.goal",
        "Parent Goal",
        index=True,
        ondelete="set null",
        domain="[('employee_ids', '=', False), ('id', '!=', id)]",
    )
    child_ids = fields.One2many("hr.appraisal.goal", "parent_id", string="Sub-goals")
    child_count = fields.Integer("Sub-goal Count", compute="_eval_child_count")
    number_of_sibling_goals = fields.Integer(
        "Sibling Goals", compute="_eval_sibling_stats", store=True
    )
    number_of_completed_sibling_goals = fields.Integer(
        "Completed Sibling Goals", compute="_eval_sibling_stats", store=True
    )
    sibling_goals_ratio = fields.Float(
        "Sibling Completion Ratio", compute="_eval_sibling_stats", store=True
    )
    usual_duration_month = fields.Integer("Expected Time (Months)", default=0)

    @api.constrains("parent_id")
    def _guard_parent_cycle(self) -> None:
        if self._has_cycle():
            raise ValidationError(self.env._("Goals cannot form a circular hierarchy."))

    @api.depends("child_ids")
    def _eval_child_count(self) -> None:
        for rec in self:
            rec.child_count = len(rec.child_ids)

    @api.depends_context("uid", "allowed_company_ids")
    def _eval_selectable_employees(self) -> None:
        allowed = self.env.user.get_employee_autocomplete_ids()
        for rec in self:
            rec.employee_autocomplete_ids = allowed

    @api.depends(
        "employee_ids",
        "employee_ids.company_id",
        "employee_ids.department_id",
        "employee_ids.job_id",
    )
    def _sync_goal_org_links(self) -> None:
        for rec in self:
            emps = rec.employee_ids.sudo()
            rec.company_id = emps[:1].company_id if emps else False
            rec.department_ids = emps.mapped("department_id")
            rec.job_ids = emps.mapped("job_id")

    @api.depends("employee_ids", "employee_ids.parent_id")
    def _sync_goal_managers(self) -> None:
        for rec in self:
            emps = rec.employee_ids.sudo()
            rec.manager_ids = emps.mapped("parent_id")

    @api.depends("child_ids", "child_ids.progression")
    def _rollup_parent_progression(self) -> None:
        for rec in self:
            if rec.child_ids:
                all_done = all(child.progression == "100" for child in rec.child_ids)
                rec.progression = "100" if all_done else "000"
            elif not rec.progression:
                rec.progression = "000"

    @api.depends("progression", "child_ids", "child_ids.children_progression")
    def _eval_recursive_fraction(self) -> None:
        for rec in self:
            if rec.child_ids:
                total = sum(child.children_progression for child in rec.child_ids)
                rec.children_progression = total / len(rec.child_ids)
            else:
                rec.children_progression = int(rec.progression or "000") / 100.0

    @api.depends(
        "progression",
        "child_ids",
        "child_ids.progression",
        "child_ids.progression_display",
    )
    def _format_progress_display(self) -> None:
        for rec in self:
            pct = round(rec.children_progression * 100.0, 2)
            if pct == int(pct):
                rec.progression_display = f"{int(pct)}%"
            else:
                rec.progression_display = f"{pct:.2f}%"

    @api.depends("parent_id", "parent_id.child_ids", "parent_id.child_ids.progression")
    def _eval_sibling_stats(self) -> None:
        parents = self.mapped("parent_id")
        all_targets = self | parents.mapped("child_ids")
        for rec in all_targets:
            if not rec.parent_id:
                rec.number_of_sibling_goals = 0
                rec.number_of_completed_sibling_goals = 0
                rec.sibling_goals_ratio = 0.0
            else:
                siblings = rec.parent_id.sudo().child_ids
                total = len(siblings)
                done = len(siblings.filtered(lambda g: g.progression == "100"))
                rec.number_of_sibling_goals = total
                rec.number_of_completed_sibling_goals = done
                rec.sibling_goals_ratio = (done / total) * 100.0 if total else 0.0

    @api.depends_context("uid", "allowed_company_ids")
    def _eval_goal_manager_flag(self) -> None:
        is_mgr = self.env.user.has_group("hr_appraisal.group_hr_appraisal_user") or (
            len(self.env.user.get_employee_autocomplete_ids()) > 1
        )
        for rec in self:
            rec.is_manager = is_mgr

    @api.model
    def _search_goal_manager_flag(self, operator: str, value: bool) -> list:
        is_mgr = self.env.user.has_group("hr_appraisal.group_hr_appraisal_user") or (
            len(self.env.user.get_employee_autocomplete_ids()) > 1
        )
        positive = (operator == "=" and bool(value)) or (operator == "!=" and not bool(value))
        return [(1, "=", 1)] if (is_mgr == positive) else [(0, "=", 1)]

    @api.depends_context("uid")
    def _eval_edit_permission(self) -> None:
        can_write = self.has_access("write")
        for rec in self:
            rec.has_edit_right = can_write

    def write(self, vals: dict) -> bool:
        parents_before = self.mapped("parent_id")
        res = super().write(vals)
        if "active" in vals:
            children = self.with_context(active_test=False).mapped("child_ids")
            mismatch = children.filtered(lambda c: c.active != vals["active"])
            if mismatch:
                mismatch.write({"active": vals["active"]})
        if "progression" in vals or "parent_id" in vals:
            affected_parents = (parents_before | self.mapped("parent_id")).exists()
            if affected_parents:
                affected_parents.sudo()._rollup_parent_progression()
                affected_parents.sudo()._format_progress_display()
                affected_parents.mapped("child_ids").sudo()._eval_sibling_stats()
        return res

    def action_confirm(self) -> bool:
        self.write({"progression": "100"})
        return True

    def _clone_template_tree(
        self,
        template: CompleteAppraisalGoal,
        employee: models.Model,
        parent_goal: CompleteAppraisalGoal | None,
        today: fields.Date,
        bucket: dict[int, list[int]],
    ) -> CompleteAppraisalGoal:
        deadline = (
            today + relativedelta(months=template.usual_duration_month)
            if template.usual_duration_month > 0
            else False
        )
        new_goal = self.sudo().create({
            "name": template.name,
            "employee_ids": [Command.set([employee.id])],
            "manager_ids": [Command.set(employee.parent_id.ids)] if employee.parent_id else [],
            "description": template.description,
            "deadline": deadline,
            "tag_ids": [Command.set(template.tag_ids.ids)],
            "template_goal_id": template.id,
            "parent_id": parent_goal.id if parent_goal else False,
            "progression": "000",
        })
        bucket.setdefault(employee.id, []).append(new_goal.id)
        for child_tpl in template.child_ids.sorted("id"):
            self._clone_template_tree(child_tpl, employee, new_goal, today, bucket)
        return new_goal

    def generate_goals(
        self,
        employee_ids: list[int],
        employee_goal_dict: dict[int, list[int]] | None = None,
    ) -> list[int]:
        """Recursively instantiate selected goal templates for each target employee."""
        bucket: dict[int, list[int]] = employee_goal_dict if employee_goal_dict is not None else {}
        employees = self.env["hr.employee"].sudo().browse(employee_ids).exists()
        today = fields.Date.context_today(self)
        created_ids: list[int] = []
        templates = self.sudo()
        # Only root templates within the selected set to avoid duplicating subtrees
        selected_set = set(templates.ids)
        roots = templates.filtered(lambda t: not t.parent_id or t.parent_id.id not in selected_set)
        for emp in employees:
            before = len(bucket.get(emp.id, []))
            for tpl in roots:
                self._clone_template_tree(tpl, emp, None, today, bucket)
            created_ids.extend(bucket.get(emp.id, [])[before:])
        return created_ids

    def action_save_as_template(self) -> dict:
        already = self.filtered("template_goal_id")
        if already:
            raise UserError(
                self.env._(
                    "These goals are already linked to a template: %s.",
                    ", ".join(already.mapped("name")),
                )
            )
        today = fields.Date.context_today(self)
        created = self.env["hr.appraisal.goal"]
        for rec in self:
            months = 0
            if rec.deadline:
                start_dt = fields.Date.to_date(rec.create_date) if rec.create_date else today
                delta_days = (rec.deadline - start_dt).days
                if delta_days > 0:
                    months = max(1, math.ceil(delta_days / 30.0))
            tpl = self.with_context(goal_is_template=True).create({
                "name": rec.name,
                "employee_ids": [Command.clear()],
                "manager_ids": [Command.clear()],
                "description": rec.description,
                "tag_ids": [Command.set(rec.tag_ids.ids)],
                "usual_duration_month": months,
            })
            rec.write({"template_goal_id": tpl.id})
            created |= tpl
        if len(created) == 1:
            return {
                "type": "ir.actions.act_window",
                "name": self.env._("Goal Template"),
                "res_model": "hr.appraisal.goal",
                "res_id": created.id,
                "view_mode": "form",
                "views": [
                    (self.env.ref("hr_appraisal.view_hr_appraisal_goal_template_form").id, "form")
                ],
                "context": {"goal_is_template": True},
            }
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Goal Templates"),
            "res_model": "hr.appraisal.goal",
            "view_mode": "list,hierarchy,form",
            "domain": [("id", "in", created.ids)],
            "context": {"goal_is_template": True},
        }

    def action_open_goal_template(self) -> dict:
        self.ensure_one()
        root = self
        while root.parent_id:
            root = root.parent_id
        return {
            "type": "ir.actions.act_window",
            "name": root.name,
            "res_model": "hr.appraisal.goal",
            "view_mode": "hierarchy,list,form",
            "views": [
                (self.env.ref("hr_appraisal.view_hr_appraisal_goal_hierarchy").id, "hierarchy"),
                (self.env.ref("hr_appraisal.view_hr_appraisal_goal_list").id, "list"),
                (self.env.ref("hr_appraisal.view_hr_appraisal_goal_form").id, "form"),
            ],
            "domain": [("id", "child_of", root.id)],
        }

    def action_select_employees(self) -> dict:
        allowed_ids = self.env.user.get_employee_autocomplete_ids().ids
        can_read_hr = self.env["hr.employee"].has_access("read")
        res_model = "hr.employee" if can_read_hr else "hr.employee.public"
        view_ref = (
            "hr_appraisal.view_hr_employee_selection_list"
            if can_read_hr
            else "hr_appraisal.view_hr_employee_public_selection_list"
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Select Employees"),
            "res_model": res_model,
            "view_mode": "list",
            "views": [(self.env.ref(view_ref).id, "list")],
            "domain": [("id", "in", allowed_ids)],
            "target": "new",
            "context": {
                "goal_template_ids": self.ids,
            },
        }

    def recursive_unlink(self) -> bool:
        descendants = self.env["hr.appraisal.goal"].with_context(active_test=False).search(
            [("id", "child_of", self.ids)]
        )
        ordered = descendants.sorted(lambda g: (g.parent_path or "").count("/"), reverse=True)
        return ordered.unlink()

    def copy(self, default: dict | None = None) -> CompleteAppraisalGoal:
        if len(self) > 1:
            selected_ids = set(self.ids)
            for rec in self:
                ancestor = rec.parent_id
                while ancestor:
                    if ancestor.id in selected_ids:
                        raise UserError(
                            self.env._(
                                "Cannot duplicate both a parent goal and its sub-goal at once. "
                                "Duplicating the parent goal copies its sub-goals automatically."
                            )
                        )
                    ancestor = ancestor.parent_id
        today = fields.Date.context_today(self)
        copies = self.env["hr.appraisal.goal"]
        for rec in self:
            overrides = dict(default or {})
            if "deadline" not in overrides and rec.deadline and rec.deadline < today:
                overrides["deadline"] = False
            if "name" not in overrides:
                overrides["name"] = self.env._("%s (Copy)", rec.name)
            new_rec = super(CompleteAppraisalGoal, rec).copy(overrides)
            for child in rec.child_ids.sorted("id"):
                child_defaults = {
                    "parent_id": new_rec.id,
                    "name": child.name,
                }
                if child.deadline and child.deadline < today:
                    child_defaults["deadline"] = False
                child.copy(child_defaults)
            copies |= new_rec
        return copies
