# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from dateutil.relativedelta import relativedelta
from odoo import api, fields, models


def _ics_escape(value: str) -> str:
    return (
        (value or "")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _format_ics_dt(dt_val: datetime) -> str:
    return dt_val.strftime("%Y%m%dT%H%M%SZ")


def build_slots_ics(slots, cal_name: str = "Planning Schedule") -> bytes:
    """Render a RFC 5545 VCALENDAR payload for ``slots``."""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Complete ERP//Planning 20.0//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_ics_escape(cal_name)}",
    ]
    now_stamp = _format_ics_dt(datetime.utcnow())
    for slot in slots.filtered(lambda s: s.start_datetime and s.end_datetime):
        summary = slot.role_id.name or "Scheduled Shift"
        desc_parts = []
        if slot.role_id:
            desc_parts.append(f"Role: {slot.role_id.name}")
        if slot.allocated_hours:
            desc_parts.append(f"Allocated Hours: {slot.allocated_hours:.2f}h")
        if slot.name:
            desc_parts.append(slot.name)
        uid = f"planning-slot-{slot.id}-{slot.access_token}@complete"
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTAMP:{now_stamp}",
                f"DTSTART:{_format_ics_dt(slot.start_datetime)}",
                f"DTEND:{_format_ics_dt(slot.end_datetime)}",
                f"SUMMARY:{_ics_escape(summary)}",
                f"DESCRIPTION:{_ics_escape(chr(10).join(desc_parts))}",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return ("\r\n".join(lines) + "\r\n").encode("utf-8")


class CompleteScheduleSnapshot(models.Model):
    _name = "planning.planning"
    _description = "Schedule Publication Snapshot"
    _order = "start_datetime desc, id desc"

    start_datetime = fields.Datetime(string="Start Date", required=True)
    end_datetime = fields.Datetime(string="Stop Date", required=True)
    include_unassigned = fields.Boolean(string="Includes Open Shifts", default=True)
    access_token = fields.Char(
        string="Security Token",
        default=lambda _rec: str(uuid.uuid4()),
        required=True,
        readonly=True,
        copy=False,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        index=True,
        default=lambda self: self.env.company,
    )
    date_start = fields.Date(string="Start Local Date", compute="_eval_local_dates")
    date_end = fields.Date(string="End Local Date", compute="_eval_local_dates")
    allow_self_unassign = fields.Boolean(
        string="Allow Self Unassign",
        compute="_eval_self_unassign_flag",
    )
    self_unassign_days_before = fields.Integer(
        string="Self Unassign Days Before",
        related="company_id.planning_self_unassign_days_before",
    )
    is_planning_preview = fields.Boolean(string="Is Preview", default=False)

    @api.depends("start_datetime", "end_datetime")
    def _eval_local_dates(self):
        tz_name = self.env.user.tz or "UTC"
        tz = ZoneInfo(tz_name)
        utc = ZoneInfo("UTC")
        for rec in self:
            if rec.start_datetime:
                rec.date_start = rec.start_datetime.replace(tzinfo=utc).astimezone(tz).date()
            else:
                rec.date_start = False
            if rec.end_datetime:
                rec.date_end = rec.end_datetime.replace(tzinfo=utc).astimezone(tz).date()
            else:
                rec.date_end = False

    @api.depends("company_id.planning_employee_unavailabilities")
    def _eval_self_unassign_flag(self):
        for rec in self:
            rec.allow_self_unassign = (
                rec.company_id.planning_employee_unavailabilities == "unassign"
            )

    def _get_employee_published_slots(self, employee):
        self.ensure_one()
        employee = employee.sudo()
        if not employee or not employee.resource_id:
            return self.env["planning.slot"]
        comp_id = self.company_id.id
        return self.env["planning.slot"].sudo().search(
            [
                ("state", "=", "2_published"),
                ("company_id", "=", comp_id),
                ("resource_ids", "in", employee.resource_id.ids),
                ("start_datetime", "<=", self.end_datetime),
                ("end_datetime", ">=", self.start_datetime),
            ],
            order="start_datetime asc",
        )

    def _get_ics_content(self, employee) -> bytes:
        self.ensure_one()
        slots = self._get_employee_published_slots(employee)
        return build_slots_ics(slots, cal_name=f"{self.company_id.name} - Planning")

    def _send_planning(self, message=None, employees=False):
        """Send schedule notification emails to ``employees``."""
        self.ensure_one()
        template = self.env.ref(
            "planning.email_template_planning_planning", raise_if_not_found=False
        )
        if not template or not employees:
            return False

        comp_id = self.company_id.id
        for emp in employees.sudo().filtered("work_email"):
            emp_slots = self._get_employee_published_slots(emp)
            open_slots = self.env["planning.slot"]
            if self.include_unassigned:
                open_domain = [
                    ("state", "=", "2_published"),
                    ("company_id", "=", comp_id),
                    ("resource_ids", "=", False),
                    ("start_datetime", "<=", self.end_datetime),
                    ("end_datetime", ">=", self.start_datetime),
                ]
                if emp.planning_role_ids:
                    open_domain.append(
                        ("role_id", "in", emp.planning_role_ids.ids + [False])
                    )
                open_slots = self.env["planning.slot"].sudo().search(open_domain)

            base_url = self.env["ir.config_parameter"].sudo().get_str("web.base.url", "")
            my_url = emp._planning_get_url(self.date_start, self.date_end)
            ics_url = f"{base_url}/planning/{self.access_token}/{emp.employee_token}.ics"
            email_ctx = {
                "planning_employee": emp,
                "planning_message": message or "",
                "planning_url": my_url,
                "planning_ics_url": ics_url,
                "planning_has_slots": bool(emp_slots),
                "planning_has_open_shifts": bool(open_slots),
                "planning_start_label": str(self.date_start or ""),
                "planning_end_label": str(self.date_end or ""),
            }
            template.sudo().with_context(**email_ctx).send_mail(
                self.id,
                email_values={"email_to": emp.work_email},
                force_send=False,
            )
        return True

    @api.autovacuum
    def _gc_planning_preview(self):
        cutoff = datetime.utcnow() - relativedelta(months=3)
        old_previews = self.search(
            [("is_planning_preview", "=", True), ("create_date", "<", cutoff)]
        )
        if old_previews:
            old_previews.unlink()
        return True
