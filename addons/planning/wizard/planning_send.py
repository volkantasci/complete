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
        compute="_eval_period_slots",
        store=True,
    )
    employee_ids = fields.Many2many(
        comodel_name="hr.employee",
        string="Employees",
        compute="_eval_target_employees",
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
        compute="_eval_missing_email_employees",
        compute_sudo=True,
        readonly=False,
    )

    @api.depends("start_datetime", "end_datetime")
    def _eval_period_slots(self):
        Slot = self.env["planning.slot"]
        extra_domain = self.env.context.get("planning_send_domain") or []
        for wiz in self:
            if not wiz.start_datetime or not wiz.end_datetime:
                wiz.slot_ids = Slot
                continue
            dom = [
                ("start_datetime", "!=", False),
                ("end_datetime", "!=", False),
                ("start_datetime", "<=", wiz.end_datetime),
                ("end_datetime", ">=", wiz.start_datetime),
                ("company_id", "in", self.env.companies.ids),
            ]
            if extra_domain:
                dom = list(extra_domain) + dom
            wiz.slot_ids = Slot.search(dom)

    @api.depends("slot_ids")
    def _eval_target_employees(self):
        for wiz in self:
            wiz.employee_ids = wiz.slot_ids.mapped("employee_ids")

    @api.depends("employee_ids", "employee_ids.work_email")
    def _eval_missing_email_employees(self):
        for wiz in self:
            wiz.employees_no_email = wiz.employee_ids.filtered(lambda e: not e.work_email)

    def get_employees_without_work_email(self):
        self.ensure_one()
        return self.employee_ids.filtered(lambda emp: not emp.work_email)

    def action_check_emails(self):
        """Check missing work emails before publishing; transition to sub-wizard if editable."""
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

    def action_send(self):
        """Publish dated shifts in range, create schedule snapshot, and email recipients."""
        self.ensure_one()
        slots = self.slot_ids.filtered(lambda s: s.start_datetime and s.end_datetime)
        if self.employee_ids:
            emp_res_ids = set(self.employee_ids.mapped("resource_id").ids)
            slots = slots.filtered(
                lambda s: (
                    (not s.resource_ids and self.include_unassigned)
                    or bool(set(s.resource_ids.ids) & emp_res_ids)
                )
            )
        elif not self.include_unassigned:
            slots = slots.filtered("resource_ids")

        if not slots:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "warning",
                    "message": _("There are no shifts to publish in the selected period."),
                    "sticky": False,
                },
            }

        slots.write({"state": "2_published", "publication_warning": False})

        snapshot = self.env["planning.planning"].create(
            {
                "start_datetime": self.start_datetime,
                "end_datetime": self.end_datetime,
                "include_unassigned": self.include_unassigned,
                "company_id": self.env.company.id,
            }
        )

        recipients = self.employee_ids
        with_email = recipients.filtered("work_email")
        without_email = recipients - with_email
        if with_email:
            snapshot._send_planning(message=self.note, employees=with_email)

        if without_email:
            msg = _(
                "Schedule published. Emails were skipped for %s employee(s) without a work email.",
                len(without_email),
            )
            notif_type = "info"
        else:
            msg = _("The schedule was successfully published and sent.")
            notif_type = "success"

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
