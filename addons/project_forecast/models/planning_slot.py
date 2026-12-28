# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import random
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_UTC = ZoneInfo("UTC")


def _as_utc(dt_val: datetime) -> datetime:
    if dt_val.tzinfo is None:
        return dt_val.replace(tzinfo=_UTC)
    return dt_val.astimezone(_UTC)


def _fmt_hours_short(hours: float) -> str:
    mins = int(round(max(0.0, hours or 0.0) * 60))
    h, m = divmod(mins, 60)
    if m == 0:
        return f"{h}h"
    return f"{h}h {m:02d}m"


class ProjectForecastPlanningSlot(models.Model):
    _inherit = "planning.slot"

    _check_project_set_if_task_set = (
        models.Constraint(
            "CHECK(task_id IS NULL OR project_id IS NOT NULL)",
            "A shift linked to a task must also carry that task's project.",
        )
    )

    project_id = fields.Many2one(
        comodel_name="project.project",
        string="Project",
        compute="_compute_project_id", store=True,
        readonly=False,
        check_company=True,
        copy=True,
        group_expand="_expand_group_projects",
        domain=lambda self: [("is_template", "=", False)],
        help="Project this shift contributes to; kept in sync with the linked task.",
    )
    task_id = fields.Many2one(
        comodel_name="project.task",
        string="Task",
        compute="_compute_task_id",
        store=True,
        readonly=False,
        check_company=True,
        copy=True,
        index="btree_not_null",
        group_expand="_expand_group_tasks",
        domain=lambda self: [("is_template", "=", False)],
        help="Task this shift contributes to; its project is filled automatically.",
    )

    # ------------------------------------------------------------------
    # Project / Task synchronisation (R8)
    # ------------------------------------------------------------------
    @api.depends("task_id", "template_id", "template_id.project_id")
    def _compute_project_id(self):
        default_project = self.env.context.get("default_project_id")
        for slot in self:
            linked_task = slot.task_id
            if linked_task:
                slot.project_id = linked_task.project_id
            elif not slot.project_id:
                template = slot.template_id
                if template and template.project_id:
                    slot.project_id = template.project_id
                elif default_project:
                    slot.project_id = default_project

    @api.depends("project_id", "template_id", "template_id.task_id")
    def _compute_task_id(self):
        for slot in self:
            if not slot.task_id:
                template = slot.template_id
                task = template.task_id if template else False
                if task and (not slot.project_id or task.project_id == slot.project_id):
                    slot.task_id = task

    @api.model
    def _expand_group_projects(self, projects, domain):
        if self.env.context.get("planning_expand_project"):
            extra = self.env["project.project"].search(
                [
                    ("is_template", "=", False),
                    ("company_id", "in", self.env.companies.ids + [False]),
                ]
            )
            return (projects | extra).sorted(key=lambda p: (p.name or "").lower())
        return projects

    @api.model
    def _expand_group_tasks(self, tasks, domain):
        if self.env.context.get("planning_expand_task"):
            extra = self.env["project.task"].search(
                [
                    ("is_template", "=", False),
                    ("company_id", "in", self.env.companies.ids + [False]),
                ]
            )
            return (tasks | extra).sorted(key=lambda t: (t.name or "").lower())
        return tasks

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        default_project = self.env.context.get("default_project_id")
        if default_project and "project_id" in fields_list and not res.get("project_id"):
            res["project_id"] = default_project
        return res

    # ------------------------------------------------------------------
    # CRUD overrides (R8 consistency, R10 publication dirty tracking)
    # ------------------------------------------------------------------
    def _publication_breaking_fields(self):
        """Fields whose modification dirties an already published shift (R10)."""
        return {"project_id", "task_id"}

    @api.model_create_multi
    def create(self, vals_list):
        Task = self.env["project.task"].sudo()
        prepared = []
        for vals in vals_list:
            row = dict(vals)
            if row.get("task_id") and "project_id" not in row:
                task_proj = Task.browse(row["task_id"]).project_id
                if task_proj:
                    row["project_id"] = task_proj.id
            prepared.append(row)
        slots = super().create(prepared)
        slots._assign_task_assignee_resources()
        return slots

    def write(self, vals):
        vals = dict(vals or {})
        breaking = set(vals) & self._publication_breaking_fields()
        res = super().write(vals)
        # R8: a task always carries its own project. When the project moves away
        # from the linked task's project (or is cleared), drop the stale task.
        if "project_id" in vals and "task_id" not in vals:
            stale = self.filtered(
                lambda s: s.task_id
                and (not vals["project_id"] or s.task_id.project_id.id != vals["project_id"])
            )
            if stale:
                stale.write({"task_id": False})
        if "task_id" in vals:
            self._assign_task_assignee_resources()
        # R10: relocating a published shift between projects or tasks flags it.
        if breaking and "publication_warning" not in vals and "state" not in vals:
            to_warn = self.filtered(lambda s: s.state == "2_published")
            if to_warn:
                super(ProjectForecastPlanningSlot, to_warn).write(
                    {"publication_warning": True}
                )
        return res

    def _assign_task_assignee_resources(self):
        """Default empty shifts onto the employee resources of the task assignees."""
        todo = self.filtered(lambda s: s.task_id and not s.resource_ids)
        if not todo:
            return
        Employee = self.env["hr.employee"].sudo()
        for slot in todo:
            employees = Employee.search(
                [
                    ("user_id", "in", slot.task_id.user_ids.ids),
                    ("company_id", "=", slot.company_id.id),
                ]
            )
            resources = employees.mapped("resource_id")
            if not resources:
                continue
            res_ids = list(resources.ids)
            for resource in resources:
                res_ids += resource.get_materials_assigned_to_human_resources()
            slot.with_context(add_materials_assigned_to_employees=False).write(
                {"resource_ids": [(6, 0, list(dict.fromkeys(res_ids)))]}
            )

    # ------------------------------------------------------------------
    # Display name
    # ------------------------------------------------------------------
    @api.depends("role_id.name", "name", "resource_ids.name", "project_id.name")
    def _compute_display_name(self):
        super()._compute_display_name()
        for slot in self:
            if slot.project_id:
                slot.display_name = f"{slot.display_name} ({slot.project_id.name})"

    # ------------------------------------------------------------------
    # Export enrichments: iCalendar description & printed schedule titles
    # ------------------------------------------------------------------
    def _get_ics_description_data(self) -> list[str]:
        """Extra description lines appended to exported shift calendar entries."""
        self.ensure_one()
        lines = []
        if self.project_id:
            lines.append(f"Project: {self.project_id.name}")
        if self.task_id:
            lines.append(f"Task: {self.task_id.name}")
        return lines

    def _print_planning_get_slot_title(self, slot, group_by=None):
        """Shift label for printed schedules, enriched with project and task."""
        group_by = group_by or []
        # Keep the base planning title (local times, allocated duration and
        # resource/role label) and append the project/task enrichment (R5/R17).
        base = super()._print_planning_get_slot_title(slot, group_by)
        suffix = []
        if slot.project_id and "project_id" not in group_by:
            suffix.append(slot.project_id.name)
        if slot.task_id and "task_id" not in group_by:
            suffix.append(slot.task_id.name)
        if suffix:
            base = f"{base} [{' - '.join(suffix)}]"
        return base

    def action_print_plannings(self, start_str, stop_str, group_by=None, domain=None):
        """Rebuild the printed weekly grid with project/task-enriched shift titles."""
        tz_name = self.env.user.tz or self.env.company.tz or "UTC"
        tz = ZoneInfo(tz_name)
        start_dt = fields.Datetime.to_datetime(start_str)
        stop_dt = fields.Datetime.to_datetime(stop_str)
        if not start_dt or not stop_dt:
            raise UserError(_("Select a valid week or month period before printing."))

        dom = list(domain or []) + [
            ("start_datetime", "<=", stop_dt),
            ("end_datetime", ">=", start_dt),
            ("start_datetime", "!=", False),
            ("end_datetime", "!=", False),
        ]
        slots = self.search(dom, order="start_datetime asc, id asc")
        if not slots:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "warning",
                    "message": _("There are no shifts to print in this period."),
                    "sticky": False,
                },
            }

        start_day = _as_utc(start_dt).astimezone(tz).date()
        end_day = _as_utc(stop_dt).astimezone(tz).date()
        weeks = []
        week_date = start_day
        by_role = bool(group_by and group_by[0] == "role_id")
        while week_date <= end_day:
            wk_end = min(end_day, week_date + timedelta(days=6))
            days = [week_date + timedelta(days=i) for i in range((wk_end - week_date).days + 1)]
            iso_wk = week_date.isocalendar()[1]
            rows_map = {}
            for slot in slots:
                ls = _as_utc(slot.start_datetime).astimezone(tz)
                le = _as_utc(slot.end_datetime).astimezone(tz)
                if le.date() < week_date or ls.date() > wk_end:
                    continue
                if by_role:
                    row_keys = [slot.role_id.name or _("Undefined Role")]
                elif slot.resource_ids:
                    row_keys = [r.name for r in slot.resource_ids]
                else:
                    row_keys = [_("Open Shifts")]
                lbl = self._print_planning_get_slot_title(slot, group_by)
                d_cur = max(week_date, ls.date())
                d_last = min(wk_end, le.date())
                while d_cur <= d_last:
                    t_start = ls.strftime("%-I:%M %p") if d_cur == ls.date() else "12:00 AM"
                    t_end = le.strftime("%-I:%M %p") if d_cur == le.date() else "11:59 PM"
                    is_partial = (
                        slot.allocated_percentage
                        and abs(slot.allocated_percentage - 100.0) > 0.5
                    )
                    pct_part = (
                        f" ({_fmt_hours_short(slot.allocated_hours)})" if is_partial else ""
                    )
                    entry = {
                        "label": f"{t_start} - {t_end}{pct_part} {lbl}".strip(),
                        "color": slot.color or 0,
                        "is_draft": slot.state == "1_draft",
                    }
                    for rk in row_keys:
                        rows_map.setdefault(rk, {d.isoformat(): [] for d in days})[
                            d_cur.isoformat()
                        ].append(entry)
                    d_cur += timedelta(days=1)
            first_labels = (_("Open Shifts"), _("Undefined Role"))
            sorted_rows = sorted(
                rows_map.items(),
                key=lambda kv: (0 if kv[0] in first_labels else 1, kv[0].lower()),
            )
            wk_span = f"{week_date.strftime('%b %-d')} - {wk_end.strftime('%b %-d, %Y')}"
            weeks.append(
                {
                    "title": f"Week {iso_wk}, {wk_span}",
                    "days": [
                        {"iso": d.isoformat(), "label": d.strftime("%a %-d")} for d in days
                    ],
                    "rows": [
                        {
                            "label": rlabel,
                            "cells": [rcells[d.isoformat()] for d in days],
                        }
                        for rlabel, rcells in sorted_rows
                    ],
                }
            )
            week_date = wk_end + timedelta(days=1)

        report_action = self.env.ref("planning.report_planning_slot").with_context(
            allow_printing_planning_report=True
        ).report_action(
            slots.ids,
            data={"weeks": weeks, "title": _("Planning Schedule")},
            config=False,
        )
        return report_action

    # ------------------------------------------------------------------
    # Auto Plan: project-aware resource prioritization
    # ------------------------------------------------------------------
    def _get_open_shifts_resources(self, resources, slot):
        """Order auto-plan candidates for ``slot``; project-familiar resources first."""
        if slot.role_id:
            tier1 = resources.filtered(lambda r: r.default_role_id == slot.role_id)
            tier2 = resources.filtered(
                lambda r: slot.role_id in r.role_ids and r.default_role_id != slot.role_id
            )
            if not tier1 and not tier2:
                tier2 = resources.filtered(lambda r: r.resource_type == "user" and r.role_ids)
        else:
            tier1 = resources.filtered(lambda r: r.resource_type == "user")
            tier2 = resources

        familiar_ids = set()
        if slot.project_id:
            familiar_slots = self.sudo().search(
                [("project_id", "=", slot.project_id.id), ("resource_ids", "!=", False)],
                limit=100,
            )
            familiar_ids = set(familiar_slots.mapped("resource_ids").ids)

        def ordered(tier):
            candidates = list(tier)
            random.shuffle(candidates)
            preferred = [r for r in candidates if r.id in familiar_ids]
            others = [r for r in candidates if r.id not in familiar_ids]
            return preferred + others

        return ordered(tier1) + ordered(tier2)

    def _auto_plan_slots(self):
        """Assign open shifts, preferring resources already familiar with the project."""
        open_slots = self.filtered(
            lambda s: not s.resource_ids and s.start_datetime and s.end_datetime
        ).sorted(key=lambda s: (s.start_datetime, s.id))
        if not open_slots:
            return {}
        Resource = self.env["resource.resource"].sudo()
        all_resources = Resource.search(
            [("active", "=", True), ("company_id", "in", self.env.companies.ids + [False])]
        )
        rollback_map = {}
        for slot in open_slots:
            chosen = None
            for cand in self._get_open_shifts_resources(all_resources, slot):
                if self._filter_available_resource_ids(
                    cand,
                    slot.start_datetime,
                    slot.end_datetime,
                    slot.allocated_percentage or 100.0,
                    exclude_slot_id=slot.id,
                ):
                    chosen = cand
                    break
            if chosen:
                rollback_map[str(slot.id)] = {
                    "allocated_hours": slot.allocated_hours,
                    "allocated_percentage": slot.allocated_percentage,
                    "state": slot.state,
                }
                res_ids = [chosen.id] + chosen.get_materials_assigned_to_human_resources()
                slot.with_context(
                    planning_keep_allocated_hours=True,
                    add_materials_assigned_to_employees=False,
                ).write({"resource_ids": [(6, 0, list(dict.fromkeys(res_ids)))]})
        return rollback_map

    def action_plan_shift(self):
        """Schedule an open shift and adopt its task assignees as resources."""
        res = super().action_plan_shift()
        self._assign_task_assignee_resources()
        return res