# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Enrich exported shift calendars with project and task context.

Complete's planning module renders iCalendar payloads through the module-level
``build_slots_ics`` helper. This module provides an equivalent renderer whose
event descriptions also carry each shift's project and task lines, and rebinds
both call sites (the schedule snapshot model helper and the controller routes)
so single-shift and whole-schedule exports stay consistent.
"""
from datetime import datetime

from odoo.addons.planning.controllers import main as planning_controllers_main
from odoo.addons.planning.models import planning_planning


def _ics_escape_text(value):
    escaped = (value or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return escaped.replace("\r\n", "\\n").replace("\n", "\\n")


def _ics_stamp(dt_val):
    return dt_val.strftime("%Y%m%dT%H%M%SZ")


def build_project_forecast_slots_ics(slots, cal_name="Planning Schedule"):
    """Render an RFC 5545 VCALENDAR payload including project/task lines."""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Complete ERP//Project Planning 20.0//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_ics_escape_text(cal_name)}",
    ]
    now_stamp = _ics_stamp(datetime.utcnow())
    for slot in slots.filtered(lambda s: s.start_datetime and s.end_datetime):
        summary = slot.role_id.name or "Scheduled Shift"
        desc_parts = []
        if slot.role_id:
            desc_parts.append(f"Role: {slot.role_id.name}")
        if slot.allocated_hours:
            desc_parts.append(f"Allocated Hours: {slot.allocated_hours:.2f}h")
        if slot.name:
            desc_parts.append(slot.name)
        if hasattr(slot, "_get_ics_description_data"):
            desc_parts.extend(slot._get_ics_description_data())
        uid = f"planning-slot-{slot.id}-{slot.access_token}@complete"
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTAMP:{now_stamp}",
                f"DTSTART:{_ics_stamp(slot.start_datetime)}",
                f"DTEND:{_ics_stamp(slot.end_datetime)}",
                f"SUMMARY:{_ics_escape_text(summary)}",
                f"DESCRIPTION:{_ics_escape_text(chr(10).join(desc_parts))}",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return ("\r\n".join(lines) + "\r\n").encode("utf-8")


# Rebind both call sites: the snapshot model helper and the controller routes.
if hasattr(planning_planning, "build_slots_ics"):
    planning_planning.build_slots_ics = build_project_forecast_slots_ics
if hasattr(planning_controllers_main, "build_slots_ics"):
    planning_controllers_main.build_slots_ics = build_project_forecast_slots_ics