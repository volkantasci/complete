# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class CompleteSchedulePublishWizard(models.TransientModel):
    _name = "planning.send"
    _description = "Publish and Send Schedule Wizard"
    _inherit = ["hr.mixin"]

    start_datetime = fields.Datetime(string="Period Start", required=True)
    end_datetime = fields.Datetime(string="Period End", required=True)
    include_unassigned = fields.Boolean(string="Include Open Shifts", default=True)
    note = fields.Text(string="Extra Message")
    slot_ids = fields.Many2many(
        comodel_name="planning.slot",
        string="Shifts",
        compute="_compute_slots_data",
        store=True,
    )
    employee_ids = fields.Many2many(
        comodel_name="hr.employee",
        string="Employees",
        compute="_compute_slots_data",
        inverse="_inverse_employee_ids",
        compute_sudo=True,
        store=True,
        readonly=False,
    )
    employees_no_email = fields.Many2many(
        comodel_name="hr.employee",
        relation="planning_send_missing_email_emp_rel",
        column1="send_id",
        column2="employee_id",
        string="Employees Missing Email",
        compute="_compute_employees_no_email",
        compute_sudo=True,
        readonly=False,
    )
    can_edit_employees = fields.Boolean(compute="_compute_can_edit_employees")

    @api.depends_context("uid")
    def _compute_can_edit_employees(self):
        can = self.env.user.has_group("hr.group_hr_user")
        for wiz in self:
            wiz.can_edit_employees = can

    def _get_slot_domain(self):
        """Domain of the shifts in the wizard period (R10).

        Keeps the period bounds and removes any start/end condition from the active view
        domain before applying the period.
        """
        self.ensure_one()
        view_domain = list(self.env.context.get("planning_send_domain") or [])
        cleaned = [
            leaf
            for leaf in view_domain
            if not (
                isinstance(leaf, (list, tuple))
                and len(leaf) == 3
                and leaf[0] in ("start_datetime", "end_datetime")
            )
        ]
        period_domain = [
            ("start_datetime", "!=", False),
            ("end_datetime", "!=", False),
            ("start_datetime", "<=", self.end_datetime),
            ("end_datetime", ">=", self.start_datetime),
            ("company_id", "in", self.env.companies.ids),
        ]
        return cleaned + period_domain

    @api.model
    def _search_employees(self, domain):
        """Search employees as the current user (no elevated read)."""
        return self.env["hr.employee"].search(domain)

    @api.depends("start_datetime", "end_datetime")
    def _compute_slots_data(self):
        Slot = self.env["planning.slot"]
        for wiz in self:
            if not wiz.start_datetime or not wiz.end_datetime:
                wiz.slot_ids = Slot
                wiz.employee_ids = self.env["hr.employee"]
                continue
            dom = wiz._get_slot_domain()
            slots = Slot.search(dom)
            wiz.slot_ids = slots
            wiz.employee_ids = slots.sudo().mapped("employee_ids")

    def _inverse_employee_ids(self):
        """Normalise the selected employees without dropping records the current user cannot read.

        A planning manager without HR rights computes this field from the
        wizard's shifts; the employee search must not strip those employees.
        """
        for wiz in self:
            found = self.env["hr.employee"].sudo().search([("id", "in", wiz.employee_ids.ids)])
            if found != wiz.employee_ids:
                super(CompleteSchedulePublishWizard, wiz).write(
                    {"employee_ids": [(6, 0, found.ids)]}
                )

    @api.depends("employee_ids", "employee_ids.work_email")
    def _compute_employees_no_email(self):
        for wiz in self:
            wiz.employees_no_email = wiz.sudo().employee_ids.filtered(
                lambda e: not e.work_email
            )

    def get_employees_without_work_email(self):
        self.ensure_one()
        return self.sudo().employee_ids.filtered(lambda emp: not emp.work_email)

    def _get_employees_missing_val(self):
        """Selected employees lacking a work email, grouped per company (R10)."""
        self.ensure_one()
        missing = self.get_employees_without_work_email().sudo()
        return {
            company_id: missing.filtered(lambda e, cid=company_id: e.company_id.id == cid)
            for company_id in missing.mapped("company_id").ids
        }

    def _get_employee_contact_skipped_message(self):
        self.ensure_one()
        return _(
            "Some employees were skipped because they have no work email address."
        )

    def action_check_emails(self):
        """Check missing work emails before publishing; transition to the missing-email
        list when the user can write employees (R10)."""
        self.ensure_one()
        if self.end_datetime <= self.start_datetime:
            raise UserError(_("Period end must be after period start."))
        missing = self.get_employees_without_work_email()
        can_edit_emp = self.env["hr.employee"].has_access("write")
        if missing and can_edit_emp and not self.env.context.get("skip_email_check"):
            view = self.env.ref("planning.complete_planning_send_missing_email_form")
            return {
                "name": _("No Email Address for Some Employees"),
                "type": "ir.actions.act_window",
                "res_model": "planning.send",
                "res_id": self.id,
                "view_mode": "form",
                "views": [[view.id, "form"]],
                "target": "new",
                "context": dict(self.env.context, skip_email_check=True),
            }
        return self.action_send()

    def _prepare_company_send_set(self, company):
        """Return ``(eligible_slots, recipients)`` for one company (R10)."""
        self.ensure_one()
        company_slots = self.sudo().slot_ids.filtered(lambda s, c=company: s.company_id == c)
        selected = self.sudo().employee_ids.filtered(lambda e, c=company: e.company_id == c)
        with_email = selected.filtered("work_email")
        with_email_res = set(with_email.mapped("resource_id").ids)
        eligible = self.env["planning.slot"]
        for slot in company_slots:
            if slot.state != "1_draft":
                continue
            is_open = not slot.resource_ids
            if is_open:
                if not self.include_unassigned:
                    continue
                eligible |= slot
                continue
            if slot.resource_ids.ids and set(slot.resource_ids.ids) & with_email_res:
                eligible |= slot
        return eligible, with_email

    def action_send(self):
        """Publish and send the selected shifts per company (R10)."""
        self.ensure_one()
        if self.end_datetime <= self.start_datetime:
            raise UserError(_("Period end must be after period start."))
        companies = (self.sudo().slot_ids.mapped("company_id") or self.env.company)
        selected_without_email = bool(self.get_employees_without_work_email())
        published_any = False
        for company in companies:
            eligible, recipients = self._prepare_company_send_set(company)
            if not eligible:
                continue
            published_any = True
            eligible.write({"state": "2_published", "publication_warning": False})
            snapshot = self.env["planning.planning"].sudo().create(
                {
                    "start_datetime": self.start_datetime,
                    "end_datetime": self.end_datetime,
                    "include_unassigned": self.include_unassigned,
                    "company_id": company.id,
                }
            )
            if recipients:
                snapshot._send_planning(message=self.note, employees=recipients)

        if not published_any:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "danger",
                    "message": _(
                        "The selection is already published or holds no shift to publish."
                    ),
                    "sticky": False,
                    "next": {"type": "ir.actions.act_window_close"},
                },
            }
        if selected_without_email:
            notif_type = "info"
            msg = self._get_employee_contact_skipped_message()
        else:
            notif_type = "success"
            msg = _("The schedule was successfully published and sent.")
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": notif_type,
                "message": msg,
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
