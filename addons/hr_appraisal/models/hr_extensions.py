# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from dateutil.relativedelta import relativedelta
from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError

PROTECTED_TEMPLATE_XMLIDS: tuple[str, ...] = (
    "hr_appraisal.mail_template_appraisal_confirmation",
    "hr_appraisal.mail_template_appraisal_reminder",
    "hr_appraisal.mail_template_appraisal_employee_request",
)


class CompleteAppraisalEmployee(models.Model):
    _inherit = "hr.employee"

    next_appraisal_date = fields.Date(
        "Next Appraisal Date",
        groups="hr.group_hr_user",
        help="Next scheduled review date. Remains empty while an open appraisal is in progress.",
    )
    last_appraisal_id = fields.Many2one(
        "hr.appraisal",
        "Last Appraisal",
        groups="hr.group_hr_user",
        ondelete="set null",
    )
    last_appraisal_state = fields.Selection(
        related="last_appraisal_id.state",
        string="Last Appraisal State",
        groups="hr.group_hr_user",
    )
    last_ongoing_appraisal_date = fields.Date(
        "Ongoing Appraisal Date",
        compute="_eval_appraisal_summaries",
        groups="hr.group_hr_user",
    )
    is_last_appraisal_late = fields.Boolean(
        "Appraisal Overdue",
        compute="_eval_appraisal_summaries",
        groups="hr.group_hr_user",
    )
    related_partner_id = fields.Many2one(
        "res.partner",
        "Related Partner",
        compute="_eval_related_partner",
        groups="hr.group_hr_user",
    )
    appraisal_ids = fields.One2many(
        "hr.appraisal",
        "employee_id",
        string="Appraisals",
        groups="hr.group_hr_user",
    )
    appraisal_count = fields.Integer(
        "Appraisal Count",
        compute="_eval_appraisal_counts",
        store=True,
        groups="hr.group_hr_user",
    )
    ongoing_appraisal_count = fields.Integer(
        "Ongoing Appraisals",
        compute="_eval_appraisal_counts",
        store=True,
        groups="hr.group_hr_user",
    )
    goals_ids = fields.Many2many(
        "hr.appraisal.goal",
        "hr_appraisal_goal_hr_employee_rel",
        "hr_employee_id",
        "hr_appraisal_goal_id",
        string="Goals",
        groups="hr.group_hr_user",
    )
    goals_count = fields.Integer(
        "Goal Count", compute="_eval_goal_counts", groups="hr.group_hr_user"
    )
    uncomplete_goals_count = fields.Integer(
        "Open Goals", compute="_eval_goal_counts", groups="hr.group_hr_user"
    )
    can_request_appraisal = fields.Boolean(
        "Can Request Appraisal",
        compute="_eval_can_request_appraisal",
        groups="hr.group_hr_user",
    )
    parent_user_id = fields.Many2one(
        "res.users", "Manager User", related="parent_id.user_id"
    )

    @api.constrains("next_appraisal_date")
    def _guard_past_next_appraisal_date(self) -> None:
        if self.env.context.get("skip_next_appraisal_check"):
            return
        today = fields.Date.context_today(self)
        for emp in self:
            if emp.next_appraisal_date and emp.next_appraisal_date < today:
                raise ValidationError(
                    self.env._("Next Appraisal Date cannot be earlier than today.")
                )

    @api.depends("appraisal_ids", "appraisal_ids.state", "appraisal_ids.active")
    def _eval_appraisal_counts(self) -> None:
        for emp in self:
            active_recs = emp.appraisal_ids.sudo().filtered("active")
            emp.appraisal_count = len(active_recs)
            emp.ongoing_appraisal_count = len(
                active_recs.filtered(lambda a: a.state in ("1_new", "2_pending"))
            )

    @api.depends("appraisal_ids.state", "appraisal_ids.date_close", "appraisal_ids.active")
    def _eval_appraisal_summaries(self) -> None:
        today = fields.Date.context_today(self)
        for emp in self:
            open_recs = emp.appraisal_ids.sudo().filtered(
                lambda a: a.active and a.state in ("1_new", "2_pending")
            ).sorted("date_close")
            if open_recs:
                dt = open_recs[0].date_close
                emp.last_ongoing_appraisal_date = dt
                emp.is_last_appraisal_late = bool(dt and dt < today)
            else:
                emp.last_ongoing_appraisal_date = False
                emp.is_last_appraisal_late = False

    @api.depends("user_id.partner_id", "work_contact_id")
    def _eval_related_partner(self) -> None:
        for emp in self:
            emp.related_partner_id = emp.user_id.partner_id or emp.work_contact_id

    @api.depends("goals_ids", "goals_ids.progression", "goals_ids.child_ids", "goals_ids.active")
    def _eval_goal_counts(self) -> None:
        for emp in self:
            leaves = emp.goals_ids.sudo().filtered(lambda g: g.active and not g.child_ids)
            emp.goals_count = len(leaves)
            emp.uncomplete_goals_count = len(leaves.filtered(lambda g: g.progression != "100"))

    @api.depends_context("uid")
    @api.depends("user_id", "parent_id.user_id", "ongoing_appraisal_count")
    def _eval_can_request_appraisal(self) -> None:
        uid = self.env.uid
        is_officer = self.env.user.has_group("hr_appraisal.group_hr_appraisal_user")
        for emp in self:
            emp.can_request_appraisal = bool(
                is_officer
                or emp.user_id.id == uid
                or emp.parent_id.user_id.id == uid
            )

    def _compute_planned_next_date(self) -> fields.Date | bool:
        self.ensure_one()
        comp = self.company_id.sudo()
        if not self.active or not comp.appraisal_plan:
            return False
        appraisals = self.env["hr.appraisal"].sudo().search([
            ("employee_id", "=", self.id),
            ("active", "=", True),
        ])
        if appraisals.filtered(lambda a: a.state in ("1_new", "2_pending")):
            return False
        today = fields.Date.context_today(self)
        done = appraisals.filtered(lambda a: a.state == "3_done").sorted("date_close", reverse=True)
        count = len(done)
        if count == 0:
            months = comp.duration_after_recruitment
            start_dt = getattr(self, "date_start", False)
            if not start_dt and "version_ids" in self._fields and self.version_ids:
                dates = [v.date_version for v in self.version_ids if v.date_version]
                start_dt = min(dates) if dates else False
            base_dt = start_dt or today
        elif count == 1:
            months = comp.duration_first_appraisal
            base_dt = done[0].date_close or today
        else:
            months = comp.duration_next_appraisal
            base_dt = done[0].date_close or today
        candidate = base_dt + relativedelta(months=months)
        if candidate < today:
            candidate = today + relativedelta(months=months)
        return candidate

    def _recompute_next_appraisal_schedule(self) -> None:
        for emp in self.sudo():
            emp.write({"next_appraisal_date": emp._compute_planned_next_date()})

    def write(self, vals: dict) -> bool:
        res = super().write(vals)
        if vals.get("active") is False:
            self.sudo().write({"next_appraisal_date": False})
        return res

    def unlink(self) -> bool:
        goal_model = self.env["hr.appraisal.goal"].sudo().with_context(active_test=False)
        managing = goal_model.search([("manager_ids", "in", self.ids)], limit=1)
        if managing:
            raise UserError(
                self.env._(
                    "Employees assigned as managers on appraisal goals cannot be deleted. "
                    "Please archive the employee instead."
                )
            )
        return super().unlink()

    def action_open_employee_appraisals(self) -> dict:
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("hr_appraisal.action_hr_appraisal")
        action["domain"] = [("employee_id", "=", self.id)]
        action["context"] = {
            "default_employee_id": self.id,
            "hide_campaign_button": True,
        }
        return action

    def action_open_employee_goals(self) -> dict:
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("hr_appraisal.action_hr_appraisal_goal")
        action["domain"] = [("employee_ids", "in", [self.id]), ("child_ids", "=", False)]
        action["context"] = {"default_employee_ids": [Command.set([self.id])]}
        return action

    def action_send_appraisal_request(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Appraisal"),
            "res_model": "hr.appraisal",
            "view_mode": "form",
            "views": [(False, "form")],
            "context": {"default_employee_id": self.id},
        }


class CompleteAppraisalEmployeePublic(models.Model):
    _inherit = "hr.employee.public"

    ongoing_appraisal_count = fields.Integer(
        "Ongoing Appraisals", compute="_eval_public_appraisal_info"
    )
    parent_user_id = fields.Many2one(
        "res.users", "Manager User", related="parent_id.user_id"
    )
    last_appraisal_id = fields.Many2one(
        "hr.appraisal", "Last Appraisal", compute="_eval_public_appraisal_info"
    )
    last_appraisal_state = fields.Selection(
        [("1_new", "Draft"), ("2_pending", "Ongoing"), ("3_done", "Done")],
        "Last Appraisal State",
        compute="_eval_public_appraisal_info",
    )
    last_appraisal_date = fields.Date(
        "Last Appraisal Date", compute="_eval_public_appraisal_info"
    )
    next_appraisal_date = fields.Date(
        "Next Appraisal Date", compute="_eval_public_appraisal_info"
    )
    can_request_appraisal = fields.Boolean(
        "Can Request Appraisal", compute="_eval_public_appraisal_info"
    )

    @api.depends_context("uid")
    def _eval_public_appraisal_info(self) -> None:
        uid = self.env.uid
        is_officer = self.env.user.has_group("hr_appraisal.group_hr_appraisal_user")
        for pub in self:
            emp = pub.employee_id.sudo()
            is_mgr = is_officer or (emp.parent_id.user_id.id == uid)
            is_self = emp.user_id.id == uid
            if is_mgr or is_self:
                last = emp.last_appraisal_id
                pub.ongoing_appraisal_count = emp.ongoing_appraisal_count
                pub.last_appraisal_id = last
                pub.last_appraisal_state = last.state if last else False
                pub.last_appraisal_date = last.date_close if last else False
                pub.next_appraisal_date = emp.next_appraisal_date if is_mgr else False
                pub.can_request_appraisal = True
            else:
                pub.ongoing_appraisal_count = 0
                pub.last_appraisal_id = False
                pub.last_appraisal_state = False
                pub.last_appraisal_date = False
                pub.next_appraisal_date = False
                pub.can_request_appraisal = False

    def action_open_last_appraisal(self) -> dict:
        self.ensure_one()
        last = self.employee_id.sudo().last_appraisal_id
        if not last:
            return self.action_send_appraisal_request()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Appraisal"),
            "res_model": "hr.appraisal",
            "res_id": last.id,
            "view_mode": "form",
            "views": [(False, "form")],
        }

    def action_send_appraisal_request(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Appraisal"),
            "res_model": "hr.appraisal",
            "view_mode": "form",
            "views": [(False, "form")],
            "context": {"default_employee_id": self.employee_id.id},
        }


class CompleteAppraisalDepartment(models.Model):
    _inherit = "hr.department"

    appraisals_to_process_count = fields.Integer(
        "Appraisals to Process", compute="_eval_dept_appraisal_count"
    )
    appraisal_template_ids = fields.Many2many(
        "hr.appraisal.template", string="Appraisal Templates"
    )
    appraisal_properties_definition = fields.PropertiesDefinition(
        "Appraisal Properties"
    )

    def _eval_dept_appraisal_count(self) -> None:
        grouped = self.env["hr.appraisal"].sudo()._read_group(
            [("department_id", "in", self.ids), ("state", "in", ["1_new", "2_pending"])],
            ["department_id"],
            ["__count"],
        )
        counts = {dept.id: cnt for dept, cnt in grouped if dept}
        for dept in self:
            dept.appraisals_to_process_count = counts.get(dept.id, 0)

    def action_open_appraisals(self) -> dict:
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("hr_appraisal.action_hr_appraisal")
        action["domain"] = [
            ("department_id", "=", self.id),
            ("state", "in", ["1_new", "2_pending"]),
        ]
        action["context"] = {"default_department_id": self.id}
        return action


class CompleteAppraisalDeparture(models.Model):
    _inherit = "hr.employee.departure"

    def _cleanup_departing_appraisals(self, employees: models.Model) -> None:
        appraisal_su = self.env["hr.appraisal"].sudo()
        goal_su = self.env["hr.appraisal.goal"].sudo()
        for emp in employees.sudo():
            open_own = appraisal_su.search([
                ("employee_id", "=", emp.id),
                ("state", "in", ["1_new", "2_pending"]),
            ])
            if open_own:
                open_own.write({"state": "1_new"})
                open_own.with_context(force_appraisal_unlink=True).unlink()
            managed = appraisal_su.search([
                ("manager_ids", "in", [emp.id]),
                ("state", "in", ["1_new", "2_pending"]),
            ])
            for appraisal in managed:
                appraisal.with_context(
                    skip_manager_ids_state_check=True
                ).write({"manager_ids": [Command.unlink(emp.id)]})
                appraisal.message_post(
                    body=self.env._(
                        "%s was removed from appraisers following employee departure registration.",
                        emp.name,
                    ),
                    subtype_xmlid="mail.mt_note",
                )
            emp_goals = goal_su.with_context(active_test=False).search(
                [("employee_ids", "in", [emp.id]), ("active", "=", True)]
            )
            sole_goals = emp_goals.filtered(
                lambda g, eid=emp.id: g.with_context(active_test=False).employee_ids.ids == [eid]
            )
            if sole_goals:
                sole_goals.write({"active": False})

    def action_register(self) -> dict:
        departing_emps = self.mapped("employee_id")
        res = super().action_register()
        self._cleanup_departing_appraisals(departing_emps)
        return res


class CompleteAppraisalUsers(models.Model):
    _inherit = "res.users"

    def get_employee_autocomplete_ids(self) -> models.Model:
        self.ensure_one()
        emp_model = self.env["hr.employee"].sudo()
        allowed_companies = self.env.companies.ids
        if self.has_group("hr_appraisal.group_hr_appraisal_user"):
            return emp_model.search([
                ("active", "=", True),
                ("company_id", "in", allowed_companies),
            ])
        own_emps = self.employee_ids.sudo().filtered(
            lambda e: e.active and e.company_id.id in allowed_companies
        )
        if not own_emps:
            return emp_model
        return emp_model.search([
            ("active", "=", True),
            ("company_id", "in", allowed_companies),
            ("id", "child_of", own_emps.ids),
        ]) | own_emps


class CompleteAppraisalMailTemplate(models.Model):
    _inherit = "mail.template"

    @api.ondelete(at_uninstall=False)
    def _protect_system_appraisal_templates(self) -> None:
        protected_ids: set[int] = set()
        for xmlid in PROTECTED_TEMPLATE_XMLIDS:
            rec = self.env.ref(xmlid, raise_if_not_found=False)
            if rec:
                protected_ids.add(rec.id)
        blocked = self.filtered(lambda t: t.id in protected_ids)
        if blocked:
            raise UserError(
                self.env._(
                    "Required appraisal notification templates cannot be deleted: %s.",
                    ", ".join(blocked.mapped("name")),
                )
            )
