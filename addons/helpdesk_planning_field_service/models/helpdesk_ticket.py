# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, datetime

from odoo import api, fields, models
from odoo.tools.safe_eval import safe_eval


class HelpdeskTicketFsm(models.Model):
    _inherit = "helpdesk.ticket"

    use_fsm = fields.Boolean(related="team_id.use_fsm")
    planning_slot_ids = fields.One2many(
        "planning.slot",
        "helpdesk_ticket_id",
        string="Interventions",
        copy=False,
    )
    planning_slot_count = fields.Integer(
        string="Shifts",
        compute="_compute_planning_slot_counts",
    )
    planning_slot_done_count = fields.Integer(
        string="Done Interventions",
        compute="_compute_planning_slot_counts",
    )
    scheduled_datetime = fields.Datetime(
        string="Scheduled Intervention",
        compute="_compute_scheduled_datetime",
        groups="planning.group_planning_user",
    )

    @api.depends("planning_slot_ids", "planning_slot_ids.state")
    def _compute_planning_slot_counts(self):
        Slot = self.env["planning.slot"].sudo()
        for ticket in self:
            slots = Slot.search([("helpdesk_ticket_id", "=", ticket.id)])
            ticket.planning_slot_count = len(slots)
            ticket.planning_slot_done_count = len(
                slots.filtered(lambda slot: slot.state == "4_completed")
            )

    @api.depends(
        "planning_slot_ids",
        "planning_slot_ids.start_datetime",
        "planning_slot_ids.end_datetime",
    )
    def _compute_scheduled_datetime(self) -> None:
        now = fields.Datetime.now()
        for ticket in self:
            slots = self.env["planning.slot"].sudo().search(
                [("helpdesk_ticket_id", "=", ticket.id)]
            )
            upcoming = slots.filtered(
                lambda slot: slot.start_datetime
                and slot.end_datetime
                and slot.end_datetime >= now
            )
            if upcoming:
                ticket.scheduled_datetime = min(upcoming.mapped("start_datetime"))
            else:
                past = slots.filtered("start_datetime")
                ticket.scheduled_datetime = (
                    max(past.mapped("start_datetime")) if past else False
                )

    def _get_intervention_action(
        self, initial_date=None, search_default=False, **kwargs
    ):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id(
            "planning.planning_action_schedule_by_resource"
        )
        raw_context = action.get("context")
        context = (
            safe_eval(raw_context, {"uid": self.env.uid})
            if isinstance(raw_context, str)
            else dict(raw_context or {})
        )
        context.update(
            {
                "default_helpdesk_ticket_id": self.id,
                "default_partner_id": self.partner_id.id or False,
                "default_company_id": self.company_id.id or self.env.company.id,
            }
        )
        initial_date = (
            initial_date
            or kwargs.get("initialDate")
            or self.env.context.get("initialDate")
        )
        if initial_date:
            if isinstance(initial_date, datetime):
                initial_date = fields.Datetime.to_string(initial_date)
            elif isinstance(initial_date, date):
                initial_date = fields.Date.to_string(initial_date)
            context["initialDate"] = initial_date
        if search_default or kwargs.get("search_default_helpdesk_ticket_id"):
            context["search_default_helpdesk_ticket_id"] = self.id
        action["context"] = context
        return action

    def action_view_interventions(self) -> dict:
        self.ensure_one()
        action = self._get_intervention_action(search_default=True)
        action["domain"] = [("helpdesk_ticket_id", "=", self.id)]
        return action

    def action_plan_intervention(self) -> dict:
        self.ensure_one()
        return self._get_intervention_action(
            initial_date=self.scheduled_datetime or fields.Datetime.now()
        )

    def _mail_get_message_subtypes(self):
        available_subtypes = super()._mail_get_message_subtypes()
        if not self.filtered("use_fsm"):
            subtype = self.env.ref(
                "helpdesk_planning_field_service.mt_ticket_intervention_completed",
                raise_if_not_found=False,
            )
            if subtype:
                available_subtypes -= subtype
        return available_subtypes
