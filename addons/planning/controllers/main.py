# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import http
from odoo.http import request
from odoo.http.stream import content_disposition

from ..models.planning_planning import build_slots_ics


class PlanningController(http.Controller):
    @http.route(
        "/planning/assign/<string:token_employee>/<int:shift_id>",
        type="http",
        auth="user",
        website=False,
    )
    def planning_self_assign(self, token_employee, shift_id, **kwargs):
        emp = (
            request.env["hr.employee"]
            .sudo()
            .search([("employee_token", "=", token_employee)], limit=1)
        )
        slot = request.env["planning.slot"].sudo().browse(shift_id).exists()
        if emp and slot and emp.user_id == request.env.user:
            try:
                slot.with_user(request.env.user).action_self_assign()
            except Exception:
                pass
        return request.redirect("/odoo/my-planning")

    @http.route(
        "/planning/unassign/<string:token_employee>/<int:shift_id>",
        type="http",
        auth="user",
        website=False,
    )
    def planning_self_unassign(self, token_employee, shift_id, **kwargs):
        emp = (
            request.env["hr.employee"]
            .sudo()
            .search([("employee_token", "=", token_employee)], limit=1)
        )
        slot = request.env["planning.slot"].sudo().browse(shift_id).exists()
        if emp and slot and emp.user_id == request.env.user:
            try:
                slot.with_user(request.env.user).action_self_unassign()
            except Exception:
                pass
        return request.redirect("/odoo/my-planning")

    @http.route(
        "/slot/<string:access_token>.ics",
        type="http",
        auth="public",
        website=False,
    )
    def planning_slot_ics(self, access_token, **kwargs):
        slot = (
            request.env["planning.slot"]
            .sudo()
            .search([("access_token", "=", access_token)], limit=1)
        )
        if not slot or not slot.start_datetime or not slot.end_datetime:
            return request.not_found()
        payload = build_slots_ics(slot, cal_name=slot.role_id.name or "Planning Shift")
        return request.make_response(
            payload,
            headers=[
                ("Content-Type", "text/calendar; charset=utf-8"),
                ("Content-Disposition", content_disposition("shift.ics")),
            ],
        )

    @http.route(
        "/planning/<string:planning_token>/<string:employee_token>.ics",
        type="http",
        auth="public",
        website=False,
    )
    def planning_schedule_ics(self, planning_token, employee_token, **kwargs):
        planning = (
            request.env["planning.planning"]
            .sudo()
            .search([("access_token", "=", planning_token)], limit=1)
        )
        emp = (
            request.env["hr.employee"]
            .sudo()
            .search([("employee_token", "=", employee_token)], limit=1)
        )
        if not planning or not emp:
            return request.not_found()
        payload = planning._get_ics_content(emp)
        return request.make_response(
            payload,
            headers=[
                ("Content-Type", "text/calendar; charset=utf-8"),
                ("Content-Disposition", content_disposition("planning_schedule.ics")),
            ],
        )
