# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from dateutil.relativedelta import relativedelta
from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

APPRAISAL_STAGES: list[tuple[str, str]] = [
    ("1_new", "Draft"),
    ("2_pending", "Ongoing"),
    ("3_done", "Done"),
]
MANAGER_ONLY_FIELDS: frozenset[str] = frozenset({
    "assessment_note",
    "manager_feedback_published",
    "note",
    "state",
})


class CompleteAppraisalRecord(models.Model):
    _name = "hr.appraisal"
    _description = "Employee Appraisal"
    _inherit = ["hr.mixin", "mail.thread", "mail.activity.mixin"]
    _order = "state, date_close, id desc"
    _rec_name = "employee_id"
    _mail_post_access = "read"

    def _initial_employee(self) -> models.Model:
        ctx = self.env.context
        active_model = ctx.get("active_model")
        active_id = ctx.get("active_id")
        if active_id and active_model in ("hr.employee", "hr.employee.public"):
            return self.env["hr.employee"].browse(active_id).exists()
        if active_id and active_model == "res.users":
            usr = self.env["res.users"].browse(active_id).exists()
            return usr.employee_id if usr else self.env["hr.employee"]
        if not self.env.user.has_group("hr_appraisal.group_hr_appraisal_user"):
            return self.env.user.employee_id
        return self.env["hr.employee"]

    def _initial_managers(self) -> models.Model:
        emp = self.env.user.employee_id
        target = self._initial_employee()
        if target and target.parent_id and target.parent_id != target:
            return target.parent_id
        if emp and emp != target:
            return emp
        return self.env["hr.employee"]

    active = fields.Boolean("Active", default=True)
    employee_id = fields.Many2one(
        "hr.employee",
        "Employee",
        required=True,
        index=True,
        ondelete="cascade",
        default=_initial_employee,
    )
    employee_user_id = fields.Many2one(
        "res.users", "Employee User", related="employee_id.user_id"
    )
    company_id = fields.Many2one(
        "res.company", "Company", related="employee_id.company_id", store=True, index=True
    )
    department_id = fields.Many2one(
        "hr.department",
        "Department",
        compute="_refresh_role_snapshot",
        store=True,
        precompute=True,
        readonly=False,
    )
    job_id = fields.Many2one(
        "hr.job",
        "Job Position",
        compute="_refresh_role_snapshot",
        store=True,
        precompute=True,
        readonly=False,
    )
    image_128 = fields.Image(related="employee_id.image_128")
    image_1920 = fields.Image(related="employee_id.image_1920")
    avatar_128 = fields.Image(related="employee_id.avatar_128")
    avatar_1920 = fields.Image(related="employee_id.avatar_1920")
    last_appraisal_id = fields.Many2one(
        "hr.appraisal",
        "Latest Appraisal",
        related="employee_id.last_appraisal_id",
        groups="base.group_user",
    )
    employee_appraisal_count = fields.Integer(
        "Appraisal Count",
        related="employee_id.appraisal_count",
        groups="base.group_user",
    )
    uncomplete_goals_count = fields.Integer(
        "Open Goals",
        related="employee_id.uncomplete_goals_count",
        groups="base.group_user",
    )
    appraisal_template_id = fields.Many2one(
        "hr.appraisal.template",
        "Template",
        check_company=True,
        compute="_pick_default_template",
        store=True,
        readonly=False,
        domain="['|', ('department_ids', '=', False), ('department_ids', 'in', department_id)]",
    )
    employee_feedback_template = fields.Html(
        "Employee Template Preview",
        compute="_eval_template_previews",
        translate=True,
    )
    manager_feedback_template = fields.Html(
        "Manager Template Preview",
        compute="_eval_template_previews",
        translate=True,
    )
    date_close = fields.Date(
        "Appraisal Date",
        required=True,
        index=True,
        default=lambda self: fields.Date.context_today(self) + relativedelta(months=1),
        help="Target completion date for both evaluation forms and the review meeting.",
    )
    next_appraisal_date = fields.Date(
        "Next Appraisal Date",
        compute="_read_next_appraisal_date",
        inverse="_write_next_appraisal_date",
        help="Upcoming scheduled review date calculated after this appraisal finishes.",
    )
    state = fields.Selection(
        APPRAISAL_STAGES,
        "Status",
        required=True,
        tracking=True,
        copy=False,
        index=True,
        group_expand=True,
        default="1_new",
    )
    manager_ids = fields.Many2many(
        "hr.employee",
        "appraisal_manager_rel",
        "appraisal_id",
        "manager_id",
        string="Appraisers",
        default=_initial_managers,
        domain=(
            "[('active', '=', True), ('company_id', 'in', allowed_company_ids), "
            "('id', '!=', employee_id)]"
        ),
    )
    is_manager = fields.Boolean("Is Manager", compute="_eval_viewer_roles")
    employee_autocomplete_ids = fields.Many2many(
        "hr.employee",
        compute="_eval_employee_autocomplete",
        string="Selectable Employees",
    )
    waiting_feedback = fields.Boolean(
        "Waiting Feedback", compute="_eval_waiting_feedback"
    )
    employee_feedback = fields.Html(
        "Stored Employee Feedback",
        compute="_seed_feedback_from_template",
        store=True,
        readonly=False,
        groups="hr_appraisal.group_hr_appraisal_user",
    )
    accessible_employee_feedback = fields.Html(
        "Employee's Feedback",
        compute="_calc_accessible_emp_feedback",
        inverse="_save_accessible_emp_feedback",
    )
    show_employee_feedback_full = fields.Boolean(
        "Employee Private Mode", compute="_eval_viewer_roles"
    )
    manager_feedback = fields.Html(
        "Stored Manager Feedback",
        compute="_seed_feedback_from_template",
        store=True,
        readonly=False,
        groups="base.group_system",
    )
    accessible_manager_feedback = fields.Html(
        "Manager's Feedback",
        compute="_calc_accessible_mgr_feedback",
        inverse="_save_accessible_mgr_feedback",
    )
    show_manager_feedback_full = fields.Boolean(
        "Manager Private Mode", compute="_eval_viewer_roles"
    )
    employee_feedback_published = fields.Boolean(
        "Shared to Appraisers", default=False, tracking=True
    )
    manager_feedback_published = fields.Boolean(
        "Shared to Employee", default=False, tracking=True
    )
    can_see_employee_publish = fields.Boolean(
        "Can Manage Employee Feedback", compute="_eval_viewer_roles"
    )
    can_see_manager_publish = fields.Boolean(
        "Can Manage Manager Feedback", compute="_eval_viewer_roles"
    )
    assessment_note = fields.Many2one(
        "hr.appraisal.note",
        "Final Rating",
        check_company=True,
        help="Overall performance rating assigned by the appraiser; hidden from the appraisee.",
    )
    note = fields.Html("Private Note")
    appraisal_plan_posted = fields.Boolean("Plan Logged", default=False)
    appraisal_properties = fields.Properties(
        "Properties",
        definition="department_id.appraisal_properties_definition",
        copy=True,
    )
    duplicate_appraisal_id = fields.Many2one(
        "hr.appraisal", "Duplicate Appraisal", compute="_detect_duplicate_draft"
    )

    @api.depends("employee_id", "state")
    def _refresh_role_snapshot(self) -> None:
        for rec in self:
            if rec.state == "1_new" and rec.employee_id:
                rec.department_id = rec.employee_id.sudo().department_id
                rec.job_id = rec.employee_id.sudo().job_id

    @api.depends("department_id", "company_id")
    def _pick_default_template(self) -> None:
        tpl_model = self.env["hr.appraisal.template"].sudo()
        for rec in self:
            comp_id = rec.company_id.id or self.env.company.id
            dept = rec.department_id
            current = rec.appraisal_template_id
            if current and current.company_id.id in (comp_id, False):
                if not current.department_ids or (dept and dept in current.department_ids):
                    continue
            candidates = tpl_model.search(
                [("company_id", "in", [comp_id, False])],
                order="sequence, description, id",
            )
            dept_match = candidates.filtered(lambda t, d=dept: d and d in t.department_ids)
            generic_match = candidates.filtered(lambda t: not t.department_ids)
            rec.appraisal_template_id = (dept_match or generic_match or candidates)[:1]

    @api.depends("appraisal_template_id")
    def _eval_template_previews(self) -> None:
        for rec in self:
            tpl = rec.appraisal_template_id.sudo()
            rec.employee_feedback_template = tpl.appraisal_employee_feedback_template or ""
            rec.manager_feedback_template = tpl.appraisal_manager_feedback_template or ""

    @api.depends("appraisal_template_id", "state")
    def _seed_feedback_from_template(self) -> None:
        for rec in self:
            tpl = rec.appraisal_template_id.sudo()
            if not tpl:
                continue
            rec_su = rec.sudo()
            if rec.state == "1_new":
                rec_su.employee_feedback = tpl.appraisal_employee_feedback_template or ""
                rec_su.manager_feedback = tpl.appraisal_manager_feedback_template or ""
            elif rec.state == "2_pending":
                if not rec_su.employee_feedback:
                    rec_su.employee_feedback = tpl.appraisal_employee_feedback_template or ""
                if not rec_su.manager_feedback:
                    rec_su.manager_feedback = tpl.appraisal_manager_feedback_template or ""

    @api.depends("employee_id.next_appraisal_date")
    def _read_next_appraisal_date(self) -> None:
        today = fields.Date.context_today(self)
        for rec in self:
            emp_date = rec.employee_id.sudo().next_appraisal_date
            rec.next_appraisal_date = max(emp_date, today) if emp_date else False

    def _write_next_appraisal_date(self) -> None:
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.employee_id:
                target = max(rec.next_appraisal_date, today) if rec.next_appraisal_date else False
                rec.employee_id.sudo().write({"next_appraisal_date": target})

    def _check_employee_hierarchy(self, employee: models.Model) -> None:
        """Non-officers may only target themselves or their reporting subtree."""
        if self.env.su:
            return
        if self.env.user.has_group("hr_appraisal.group_hr_appraisal_user"):
            return
        if not employee:
            return
        uid = self.env.uid
        employee_su = employee.sudo()
        user_emps = self.env.user.employee_ids.sudo()
        own_ids = set(user_emps.ids)
        if employee_su.user_id.id == uid or employee_su.id in own_ids:
            return
        if own_ids and self.env["hr.employee"].sudo().search_count([
            ("id", "=", employee_su.id),
            ("id", "child_of", list(own_ids)),
        ]):
            return
        raise AccessError(
            self.env._(
                "You can only create or move appraisals for yourself or your team."
            )
        )

    @api.depends_context("uid")
    @api.depends(
        "employee_id",
        "employee_id.user_id",
        "manager_ids",
        "manager_ids.user_id",
        "state",
        "employee_feedback_published",
        "manager_feedback_published",
    )
    def _eval_viewer_roles(self) -> None:
        uid = self.env.uid
        is_officer = self.env.user.has_group("hr_appraisal.group_hr_appraisal_user")
        user_emps = self.env.user.employee_ids.sudo()
        subtree_ids: set[int] = set()
        if user_emps and not is_officer:
            subtree_ids = set(
                self.env["hr.employee"].sudo().search([("id", "child_of", user_emps.ids)]).ids
            )
        for rec in self:
            emp_uid = rec.employee_id.sudo().user_id.id
            mgr_uids = set(rec.manager_ids.sudo().mapped("user_id").ids)
            is_self = bool(emp_uid and emp_uid == uid)
            is_appraiser = uid in mgr_uids
            in_subtree = bool(rec.employee_id and rec.employee_id.id in subtree_ids and not is_self)
            rec.is_manager = bool(
                not is_self and (is_officer or is_appraiser or in_subtree)
            )
            is_third_party_officer = (
                is_officer and rec.state != "1_new" and not is_self and not is_appraiser
            )
            rec.can_see_employee_publish = is_self or is_third_party_officer
            rec.can_see_manager_publish = is_appraiser or is_third_party_officer
            rec.show_employee_feedback_full = is_self and not rec.employee_feedback_published
            rec.show_manager_feedback_full = is_appraiser and not rec.manager_feedback_published

    @api.depends_context("uid", "allowed_company_ids")
    def _eval_employee_autocomplete(self) -> None:
        allowed = self.env.user.get_employee_autocomplete_ids()
        for rec in self:
            rec.employee_autocomplete_ids = allowed

    @api.depends("employee_feedback_published", "manager_feedback_published")
    def _eval_waiting_feedback(self) -> None:
        for rec in self:
            rec.waiting_feedback = (
                not rec.employee_feedback_published or not rec.manager_feedback_published
            )

    @api.depends_context("uid")
    @api.depends("employee_feedback", "employee_feedback_published", "can_see_employee_publish")
    def _calc_accessible_emp_feedback(self) -> None:
        hidden_text = self.env._("Unpublished")
        for rec in self:
            if self.env.su or rec.employee_feedback_published or rec.can_see_employee_publish:
                rec.accessible_employee_feedback = rec.sudo().employee_feedback
            else:
                rec.accessible_employee_feedback = hidden_text

    def _save_accessible_emp_feedback(self) -> None:
        for rec in self:
            if not self.env.su and not rec.can_see_employee_publish:
                raise AccessError(
                    self.env._("You are not allowed to modify the employee's self-evaluation.")
                )
            rec.sudo().write({"employee_feedback": rec.accessible_employee_feedback})

    @api.depends_context("uid")
    @api.depends("manager_feedback", "manager_feedback_published", "can_see_manager_publish")
    def _calc_accessible_mgr_feedback(self) -> None:
        hidden_text = self.env._("Unpublished")
        for rec in self:
            if self.env.su or rec.manager_feedback_published or rec.can_see_manager_publish:
                rec.accessible_manager_feedback = rec.sudo().manager_feedback
            else:
                rec.accessible_manager_feedback = hidden_text

    def _save_accessible_mgr_feedback(self) -> None:
        for rec in self:
            if not self.env.su and not rec.can_see_manager_publish:
                raise AccessError(
                    self.env._("You are not allowed to modify the manager's evaluation.")
                )
            rec.sudo().write({"manager_feedback": rec.accessible_manager_feedback})

    @api.depends("employee_id", "manager_ids", "state")
    def _detect_duplicate_draft(self) -> None:
        for rec in self:
            if not rec.employee_id or rec.state != "1_new":
                rec.duplicate_appraisal_id = False
                continue
            self_id = rec._origin.id or 0
            target_mgrs = set(rec.manager_ids.ids)
            matches = self.sudo().search([
                ("employee_id", "=", rec.employee_id.id),
                ("state", "in", ["1_new", "2_pending"]),
            ])
            found = matches.filtered(
                lambda a, tm=target_mgrs, sid=self_id: a.id != sid and set(a.manager_ids.ids) == tm
            )[:1]
            rec.duplicate_appraisal_id = found

    @api.onchange("employee_id")
    def _onchange_selected_employee(self) -> None:
        if not self.employee_id:
            return
        emp = self.employee_id.sudo()
        mgrs = self.env["hr.employee"]
        if emp.parent_id and emp.parent_id != emp:
            mgrs |= emp.parent_id
        caller_emp = self.env.user.employee_id.sudo()
        if (
            caller_emp
            and caller_emp != emp
            and not self.env.user.has_group("hr_appraisal.group_hr_appraisal_user")
        ):
            mgrs |= caller_emp
        self.manager_ids = mgrs
        self.department_id = emp.department_id
        self.job_id = emp.job_id

    def _is_self_appraisal(self) -> bool:
        self.ensure_one()
        emp_uid = self.employee_id.sudo().user_id.id
        return bool(emp_uid and emp_uid == self.env.uid)

    def _assert_not_self_manager_write(self, vals: dict) -> None:
        if self.env.su:
            return
        touched = MANAGER_ONLY_FIELDS.intersection(vals)
        if not touched:
            return
        for rec in self:
            if rec._is_self_appraisal():
                raise AccessError(
                    self.env._(
                        "You cannot modify restricted review fields on your own appraisal: %s.",
                        ", ".join(sorted(touched)),
                    )
                )
            if not rec.is_manager:
                raise AccessError(
                    self.env._(
                        "Only assigned appraisers or appraisal officers may change: %s.",
                        ", ".join(sorted(touched)),
                    )
                )

    def _subscribe_participants(self) -> None:
        for rec in self.sudo():
            partners = self.env["res.partner"]
            for emp in rec.employee_id | rec.manager_ids:
                partner = emp.user_id.partner_id or emp.work_contact_id
                if partner:
                    partners |= partner
            if partners:
                rec.message_subscribe(partner_ids=partners.ids)

    def _refresh_employee_pointers(self, employees: models.Model) -> None:
        appraisal_su = self.sudo()
        for emp in employees.sudo().exists():
            latest = appraisal_su.search(
                [("employee_id", "=", emp.id), ("active", "=", True)],
                order="date_close desc, id desc",
                limit=1,
            )
            emp.write({"last_appraisal_id": latest.id if latest else False})
            emp._recompute_next_appraisal_schedule()

    def read(self, fields: list[str] | None = None, load: str = "_classic_read") -> list[dict]:
        rows = super().read(fields=fields, load=load)
        if self.env.su or not rows:
            return rows
        uid = self.env.uid
        self_ids = {
            rec.id
            for rec in self.sudo()
            if rec.employee_id.user_id.id == uid
        }
        if not self_ids:
            return rows
        for row in rows:
            if row.get("id") in self_ids:
                if "assessment_note" in row:
                    row["assessment_note"] = False
                if "note" in row:
                    row["note"] = False
        return rows

    @api.model_create_multi
    def create(self, vals_list: list[dict]) -> CompleteAppraisalRecord:
        if not self.env.su:
            employee_model = self.env["hr.employee"].sudo()
            for vals in vals_list:
                if vals.get("employee_id"):
                    self._check_employee_hierarchy(
                        employee_model.browse(vals["employee_id"]).exists()
                    )
        if not self.env.su:
            uid = self.env.uid
            is_officer = self.env.user.has_group("hr_appraisal.group_hr_appraisal_user")
            user_emps = self.env.user.employee_ids.sudo()
            for vals in vals_list:
                emp_id = vals.get("employee_id")
                emp_model = self.env["hr.employee"].sudo()
                emp = emp_model.browse(emp_id) if emp_id else emp_model
                is_self = bool(emp.user_id.id and emp.user_id.id == uid)
                restricted_hit: list[str] = []
                if vals.get("assessment_note"):
                    restricted_hit.append("assessment_note")
                if vals.get("note"):
                    restricted_hit.append("note")
                if vals.get("manager_feedback_published"):
                    restricted_hit.append("manager_feedback_published")
                if vals.get("state") and vals["state"] != "1_new":
                    restricted_hit.append("state")
                if restricted_hit:
                    if is_self:
                        raise AccessError(
                            self.env._(
                                "You cannot set restricted review fields "
                                "on your own appraisal: %s.",
                                ", ".join(sorted(restricted_hit)),
                            )
                        )
                    in_team = bool(
                        user_emps
                        and emp
                        and self.env["hr.employee"].sudo().search_count(
                            [("id", "=", emp.id), ("id", "child_of", user_emps.ids)]
                        )
                    )
                    if not (is_officer or in_team):
                        raise AccessError(
                            self.env._(
                                "Only assigned appraisers or appraisal officers may set: %s.",
                                ", ".join(sorted(restricted_hit)),
                            )
                        )
        prepared: list[dict] = []
        for vals in vals_list:
            row = dict(vals)
            emp_id = row.get("employee_id")
            if emp_id and "manager_ids" not in row:
                emp = self.env["hr.employee"].sudo().browse(emp_id)
                mgr_ids: list[int] = []
                if emp.parent_id and emp.parent_id.id != emp.id:
                    mgr_ids.append(emp.parent_id.id)
                caller_emp = self.env.user.employee_id.sudo()
                if (
                    caller_emp
                    and caller_emp.id != emp.id
                    and caller_emp.id not in mgr_ids
                    and not self.env.user.has_group("hr_appraisal.group_hr_appraisal_user")
                ):
                    mgr_ids.append(caller_emp.id)
                if mgr_ids:
                    row["manager_ids"] = [Command.set(mgr_ids)]
            prepared.append(row)
        records = super().create(prepared)
        # Ensure feedback templates populate even when a regular employee requests a review
        for rec in records:
            tpl = rec.appraisal_template_id.sudo()
            rec_su = rec.sudo()
            updates: dict = {}
            if tpl:
                if not rec_su.employee_feedback and tpl.appraisal_employee_feedback_template:
                    updates["employee_feedback"] = tpl.appraisal_employee_feedback_template
                if not rec_su.manager_feedback and tpl.appraisal_manager_feedback_template:
                    updates["manager_feedback"] = tpl.appraisal_manager_feedback_template
            emp_su = rec.employee_id.sudo()
            if emp_su and not rec_su.department_id and emp_su.department_id:
                updates["department_id"] = emp_su.department_id.id
            if emp_su and not rec_su.job_id and emp_su.job_id:
                updates["job_id"] = emp_su.job_id.id
            if updates:
                rec_su.write(updates)
        records._subscribe_participants()
        records._refresh_employee_pointers(records.mapped("employee_id"))
        if not self.env.su:
            for rec in records.filtered(lambda r: r._is_self_appraisal()):
                emp_su = rec.employee_id.sudo()
                latest = self.sudo().search(
                    [
                        ("employee_id", "=", emp_su.id),
                        ("active", "=", True),
                        ("id", "!=", rec.id),
                    ],
                    order="date_close desc, id desc",
                    limit=1,
                )
                emp_su.write(
                    {"last_appraisal_id": latest.id if latest else False}
                )
        return records

    def write(self, vals: dict) -> bool:
        if "manager_ids" in vals and not self.env.context.get(
            "skip_manager_ids_state_check"
        ):
            locked = self.filtered(lambda r: r.state != "1_new")
            if locked:
                raise ValidationError(
                    self.env._(
                        "Appraisers can only be changed on Draft appraisals: %s.",
                        ", ".join(locked.mapped("display_name")),
                    )
                )
        if "employee_id" in vals and vals.get("employee_id"):
            new_emp = self.env["hr.employee"].sudo().browse(
                vals["employee_id"]
            ).exists()
            if new_emp:
                self._check_employee_hierarchy(new_emp)
            for rec in self:
                old_emp = rec.employee_id
                if old_emp and old_emp.id != new_emp.id:
                    self._check_employee_hierarchy(old_emp)
        if vals.get("state") == "3_done" and not vals.get("date_close"):
            vals = {
                **vals,
                "date_close": fields.Date.context_today(self),
            }
        if not self.env.su:
            reopening_only = vals.get("state") == "2_pending" and set(vals).issubset(
                {"state", "employee_feedback_published", "manager_feedback_published"}
            )
            done_records = self.filtered(lambda r: r.state == "3_done")
            if done_records and not reopening_only:
                allowed_done_fields = {"next_appraisal_date", "active"}
                if not set(vals).issubset(allowed_done_fields):
                    raise AccessError(
                        self.env._(
                            "Completed appraisals are locked. "
                            "Reopen the appraisal before editing."
                        )
                    )
            self._assert_not_self_manager_write(vals)
            if "employee_feedback_published" in vals:
                for rec in self:
                    if not rec._is_self_appraisal() and not rec.is_manager:
                        raise AccessError(
                            self.env._(
                                "You are not authorized to change employee feedback visibility."
                            )
                        )
        force_publish_targets = self.env["hr.appraisal"]
        if (
            vals.get("employee_feedback_published") is True
            and not self.env.context.get("skip_force_publish_log")
            and not self.env.su
        ):
            force_publish_targets = self.filtered(
                lambda r: not r.employee_feedback_published and not r._is_self_appraisal()
            )
        prev_employees = self.mapped("employee_id")
        res = super().write(vals)
        for rec in force_publish_targets:
            rec.sudo().message_post(
                body=self.env._(
                    "%s published the employee's self-evaluation before the employee shared it.",
                    self.env.user.display_name,
                ),
                subtype_xmlid="mail.mt_note",
            )
        if "manager_ids" in vals or "employee_id" in vals:
            self._subscribe_participants()
        if any(k in vals for k in ("state", "active", "date_close", "employee_id")):
            self._refresh_employee_pointers(prev_employees | self.mapped("employee_id"))
        return res

    def unlink(self) -> bool:
        if not self.env.context.get("force_appraisal_unlink"):
            non_draft = self.filtered(lambda r: r.state != "1_new")
            if non_draft:
                raise UserError(
                    self.env._(
                        "Only Draft appraisals can be deleted. Reset ongoing appraisals first."
                    )
                )
        affected_employees = self.mapped("employee_id")
        res = super().unlink()
        if affected_employees:
            self._refresh_employee_pointers(affected_employees)
        return res

    def _schedule_todo_activities(self, summary_emp: str, summary_mgr: str) -> None:
        todo_type = self.env.ref("mail.mail_activity_data_todo", raise_if_not_found=False)
        for rec in self.sudo():
            emp_user = rec.employee_id.user_id
            if emp_user:
                rec.activity_schedule(
                    activity_type_id=todo_type.id if todo_type else False,
                    summary=summary_emp,
                    user_id=emp_user.id,
                    date_deadline=rec.date_close,
                )
            for mgr in rec.manager_ids:
                if mgr.user_id:
                    rec.activity_schedule(
                        activity_type_id=todo_type.id if todo_type else False,
                        summary=summary_mgr,
                        user_id=mgr.user_id.id,
                        date_deadline=rec.date_close,
                    )

    def _assert_manager_action(self) -> None:
        if self.env.su:
            return
        for rec in self:
            if rec._is_self_appraisal() or not rec.is_manager:
                raise AccessError(
                    self.env._(
                        "Only an assigned appraiser or appraisal officer "
                        "can change the review stage."
                    )
                )

    def action_confirm(self) -> dict | bool:
        self._assert_manager_action()
        drafts = self.filtered(lambda r: r.state == "1_new")
        skipped = self - drafts
        if not drafts:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": self.env._("No draft appraisals"),
                    "message": self.env._("Only appraisals in Draft stage can be confirmed."),
                    "type": "warning",
                    "sticky": False,
                },
            }
        from_cron = bool(self.env.context.get("from_cron"))
        for rec in drafts:
            rec_su = rec.sudo()
            rec_su.activity_ids.action_feedback(feedback=self.env._("Appraisal confirmed."))
            rec_su.write({
                "state": "2_pending",
                "employee_feedback_published": False,
                "manager_feedback_published": False,
            })
            tpl = rec.company_id.sudo().appraisal_confirm_mail_template or self.env.ref(
                "hr_appraisal.mail_template_appraisal_confirmation",
                raise_if_not_found=False,
            )
            if tpl:
                tpl.sudo().send_mail(rec.id, force_send=False)
            if not from_cron:
                rec._schedule_todo_activities(
                    summary_emp=self.env._("Complete self-evaluation"),
                    summary_mgr=self.env._(
                        "Prepare appraisal feedback for %s", rec.employee_id.name
                    ),
                )
        if skipped:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": self.env._("Partially confirmed"),
                    "message": self.env._(
                        "%s draft appraisal(s) confirmed; %s skipped "
                        "because they were not in Draft.",
                        len(drafts),
                        len(skipped),
                    ),
                    "type": "warning",
                    "sticky": False,
                },
            }
        return True

    def action_done(self) -> bool:
        self._assert_manager_action()
        ongoing = self.filtered(lambda r: r.state == "2_pending")
        if ongoing:
            ongoing.sudo().write(
                {"date_close": fields.Date.context_today(self)}
            )
        for rec in ongoing:
            rec_su = rec.sudo()
            rec_su.activity_ids.action_feedback(feedback=self.env._("Appraisal completed."))
            rec_su.with_context(skip_force_publish_log=True).write({
                "state": "3_done",
                "employee_feedback_published": True,
                "manager_feedback_published": True,
            })
            rec_su.message_post(
                body=self.env._(
                    "The performance appraisal for %s has been finalized.",
                    rec.employee_id.name,
                ),
                subtype_xmlid="mail.mt_comment",
            )
            if rec.company_id.sudo().appraisal_plan and not rec_su.appraisal_plan_posted:
                next_dt = rec.employee_id.sudo().next_appraisal_date
                if next_dt:
                    rec_su.write({"appraisal_plan_posted": True})
                    rec_su.message_post(
                        body=self.env._(
                            "Next automatic appraisal is scheduled for %s.",
                            fields.Date.to_string(next_dt),
                        ),
                        subtype_xmlid="mail.mt_note",
                    )
        return True

    def action_back(self) -> bool:
        self._assert_manager_action()
        ongoing = self.filtered(lambda r: r.state == "2_pending")
        for rec in ongoing:
            tpl = rec.appraisal_template_id.sudo()
            vals: dict = {
                "state": "1_new",
                "assessment_note": False,
                "employee_feedback_published": False,
                "manager_feedback_published": False,
            }
            if tpl:
                vals["employee_feedback"] = tpl.appraisal_employee_feedback_template or ""
                vals["manager_feedback"] = tpl.appraisal_manager_feedback_template or ""
            rec.sudo().write(vals)
        return True

    def action_reopen(self) -> bool:
        self._assert_manager_action()
        completed = self.filtered(lambda r: r.state == "3_done")
        if completed:
            completed.sudo().write({
                "state": "2_pending",
                "employee_feedback_published": False,
                "manager_feedback_published": False,
            })
        return True

    def action_calendar_event(self) -> dict:
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("calendar.action_calendar_event")
        partner_ids = set(self.env.user.partner_id.ids)
        for emp in (self.employee_id | self.manager_ids).sudo():
            partner = emp.user_id.partner_id or emp.work_contact_id
            if partner:
                partner_ids.add(partner.id)
        action["context"] = {
            "default_partner_ids": sorted(partner_ids),
            "default_name": self.env._("Appraisal Meeting: %s", self.employee_id.name),
            "initial_date": fields.Date.to_string(self.date_close),
            "search_default_partner_ids": self.employee_id.sudo().user_id.partner_id.id or False,
        }
        return action

    def action_open_goals(self) -> dict:
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("hr_appraisal.action_hr_appraisal_goal")
        action["domain"] = [
            ("employee_ids", "in", [self.employee_id.id]),
            ("child_ids", "=", False),
        ]
        action["context"] = {
            "default_employee_ids": [Command.set([self.employee_id.id])],
        }
        return action

    def action_open_employee_appraisals(self) -> dict:
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("hr_appraisal.action_hr_appraisal")
        action["domain"] = [("employee_id", "=", self.employee_id.id)]
        action["context"] = {
            "default_employee_id": self.employee_id.id,
            "hide_campaign_button": True,
        }
        return action

    def action_send_appraisal_request(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Appraisal Request"),
            "res_model": "request.appraisal",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {
                "default_appraisal_id": self.id,
            },
        }

    @api.model
    def _can_launch_appraisal_campaign(self) -> bool:
        if self.env.user.has_group("hr_appraisal.group_hr_appraisal_user"):
            return True
        return len(self.env.user.get_employee_autocomplete_ids()) > 1

    @api.model
    def action_open_appraisal_campaign_wizard(self) -> dict:
        ctx = dict(self.env.context)
        if ctx.get("active_model") == "hr.employee" and ctx.get("active_ids"):
            ctx["default_employee_ids"] = [Command.set(ctx["active_ids"])]
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Appraisal Campaign"),
            "res_model": "hr.appraisal.campaign.wizard",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": ctx,
        }

    def action_open_feedback_popup(self) -> dict:
        self.ensure_one()
        fb_type = self.env.context.get("feedback_type", "employee")
        title = (
            self.env._("Employee's Feedback")
            if fb_type == "employee"
            else self.env._("Manager's Feedback")
        )
        return {
            "type": "ir.actions.act_window",
            "name": title,
            "res_model": "hr.appraisal",
            "res_id": self.id,
            "view_mode": "form",
            "views": [(self.env.ref("hr_appraisal.view_hr_appraisal_feedback_popup").id, "form")],
            "target": "new",
            "context": {**self.env.context, "feedback_type": fb_type},
        }

    def action_batch_send_email(self) -> dict:
        if len(self) == 1:
            return self.action_send_appraisal_request()
        for rec in self:
            wiz = self.env["request.appraisal"].create({"appraisal_id": rec.id})
            wiz.action_invite()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Emails sent"),
                "message": self.env._("Sent notifications for %s appraisal(s).", len(self)),
                "type": "success",
                "sticky": False,
            },
        }
