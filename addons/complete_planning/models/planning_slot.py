# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Resource and shift planning slots with Gantt scheduling and conflict detection."""

from __future__ import annotations

from datetime import datetime, time, timedelta

from markupsafe import Markup, escape
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class CompletePlanningSlot(models.Model):
    _name = "complete.planning.slot"
    _description = "Planning Shift"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "shift_start, id"

    name = fields.Char(
        string="Shift Label",
        compute="_compute_name",
        store=True,
        readonly=False,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    employee_id = fields.Many2one(
        "hr.employee",
        string="Employee",
        index=True,
        tracking=True,
        help="Leave blank to create an Open Shift that employees can claim.",
    )
    resource_id = fields.Many2one(
        "resource.resource",
        related="employee_id.resource_id",
        store=True,
        readonly=True,
    )
    role_id = fields.Many2one(
        "complete.planning.role",
        string="Role",
        index=True,
        tracking=True,
    )
    color = fields.Integer(related="role_id.color", readonly=True)
    shift_start = fields.Datetime(string="Shift Start", required=True, index=True, tracking=True)
    shift_end = fields.Datetime(string="Shift End", required=True, index=True, tracking=True)
    load_percent = fields.Float(
        string="Load %",
        default=100.0,
        required=True,
    )
    planned_hours = fields.Float(
        string="Planned Hours",
        compute="_compute_planned_hours",
        store=True,
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("published", "Published"),
        ],
        default="draft",
        required=True,
        index=True,
        tracking=True,
    )
    conflict_count = fields.Integer(
        string="Conflicting Shifts",
        compute="_compute_conflict_count",
    )
    note = fields.Text(string="Notes")

    @api.depends("role_id", "employee_id")
    def _compute_name(self):
        for slot in self:
            if slot.name:
                continue
            labels = [x.name for x in (slot.role_id, slot.employee_id) if x]
            slot.name = " — ".join(labels) if labels else _("Open Shift")

    @api.depends("shift_start", "shift_end", "load_percent")
    def _compute_planned_hours(self):
        for slot in self:
            if slot.shift_start and slot.shift_end and slot.shift_end > slot.shift_start:
                secs = (slot.shift_end - slot.shift_start).total_seconds()
                slot.planned_hours = round((secs / 3600.0) * (slot.load_percent / 100.0), 2)
            else:
                slot.planned_hours = 0.0

    @api.depends("employee_id", "shift_start", "shift_end")
    def _compute_conflict_count(self):
        for slot in self:
            if not slot.employee_id or not slot.shift_start or not slot.shift_end:
                slot.conflict_count = 0
                continue
            criteria = [
                ("employee_id", "=", slot.employee_id.id),
                ("shift_start", "<", slot.shift_end),
                ("shift_end", ">", slot.shift_start),
            ]
            if isinstance(slot.id, int):
                criteria.append(("id", "!=", slot.id))
            slot.conflict_count = self.search_count(criteria)

    @api.constrains("shift_start", "shift_end", "load_percent")
    def _check_slot_validity(self):
        for slot in self:
            if slot.shift_start and slot.shift_end and slot.shift_start >= slot.shift_end:
                raise ValidationError(_("Shift end time must be strictly after start time."))
            if slot.load_percent <= 0.0 or slot.load_percent > 100.0:
                raise ValidationError(_("Load percentage must be between 0 and 100."))

    def action_publish(self):
        """Publish selected draft shifts and notify assigned employees in chatter."""
        pending = self.filtered(lambda s: s.state == "draft")
        pending.write({"state": "published"})
        for slot in pending:
            partner_ids = []
            if slot.employee_id and slot.employee_id.work_contact_id:
                partner_ids.append(slot.employee_id.work_contact_id.id)
            elif slot.employee_id and slot.employee_id.user_id:
                partner_ids.append(slot.employee_id.user_id.partner_id.id)
            body = Markup("<p>%s</p>") % escape(
                _(
                    "Shift published: %(start)s → %(end)s (%(hours).2fh).",
                    start=slot.shift_start,
                    end=slot.shift_end,
                    hours=slot.planned_hours,
                )
            )
            slot.message_post(
                body=body,
                partner_ids=partner_ids,
                subtype_xmlid="mail.mt_note",
            )
        return True

    def action_reset_draft(self):
        self.write({"state": "draft"})
        return True

    def action_claim_open_shift(self):
        """Assign the current user's employee record to an open published shift."""
        employee = self.env["hr.employee"].search(
            [("user_id", "=", self.env.uid), ("company_id", "=", self.env.company.id)],
            limit=1,
        )
        if not employee:
            raise UserError(_("Your user account is not linked to an employee in this company."))
        for slot in self:
            if slot.employee_id:
                raise UserError(_("This shift is already assigned to %s.", slot.employee_id.name))
            if slot.state != "published":
                raise UserError(_("Only published open shifts can be claimed."))
            slot.sudo().write({"employee_id": employee.id})
            slot.sudo().message_post(
                body=Markup("<p>%s</p>") % escape(_("Open shift claimed by %s.", employee.name)),
                subtype_xmlid="mail.mt_note",
            )
        return True

    @api.model
    def action_copy_previous_week(self, target_week_start=None):
        """Duplicate slots from the prior 7-day window into target week as draft shifts."""
        today = fields.Date.context_today(self)
        week_start_date = (
            fields.Date.to_date(target_week_start)
            if target_week_start
            else today - timedelta(days=today.weekday())
        )
        prev_start = datetime.combine(week_start_date - timedelta(days=7), time.min)
        prev_end = datetime.combine(week_start_date, time.min)

        source_slots = self.search(
            [
                ("company_id", "=", self.env.company.id),
                ("shift_start", ">=", prev_start),
                ("shift_start", "<", prev_end),
            ]
        )
        created = self.env["complete.planning.slot"].browse()
        one_week = timedelta(days=7)
        for src in source_slots:
            new_start = src.shift_start + one_week
            new_end = src.shift_end + one_week
            already_exists = self.search_count(
                [
                    ("company_id", "=", src.company_id.id),
                    ("employee_id", "=", src.employee_id.id),
                    ("role_id", "=", src.role_id.id),
                    ("shift_start", "=", new_start),
                    ("shift_end", "=", new_end),
                ]
            )
            if already_exists:
                continue
            created |= src.copy(
                {
                    "shift_start": new_start,
                    "shift_end": new_end,
                    "state": "draft",
                }
            )
        return created
