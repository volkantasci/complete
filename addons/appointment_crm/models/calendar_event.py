# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from markupsafe import Markup
from odoo import api, fields, models


class CalendarEvent(models.Model):
    _inherit = "calendar.event"

    appointment_opportunity_id = fields.Many2one(
        "crm.lead",
        string="Appointment Opportunity",
        readonly=True,
        copy=False,
        index="btree_not_null",
        ondelete="set null",
    )

    @api.model_create_multi
    def create(self, vals_list):
        events = super().create(vals_list)
        events._appointment_crm_create_opportunity()
        return events

    def _appointment_crm_create_opportunity(self):
        for event in self:
            app_type = event.appointment_type_id
            if not app_type or not app_type.create_opportunity:
                continue
            if event.appointment_opportunity_id or event.appointment_status == "cancelled":
                continue
            lead = event._appointment_crm_build_opportunity()
            if lead:
                event.sudo().appointment_opportunity_id = lead.id
                event._appointment_crm_log_in_chatter(lead)

    def _appointment_crm_salesperson(self):
        self.ensure_one()
        app_type = self.appointment_type_id
        if app_type.schedule_based_on == "resources":
            return app_type.create_uid
        return self.user_id or app_type.responsible_id or app_type.create_uid

    def _appointment_crm_partner_details(self):
        self.ensure_one()
        booker = self.appointment_booker_id or self.partner_ids[:1]
        email = booker.email or self.partner_ids.filtered("email")[:1].email or ""
        phone = booker.phone or self.partner_ids.filtered("phone")[:1].phone or ""
        return booker, email, phone

    def _appointment_crm_internal_notes(self):
        self.ensure_one()
        rows = []
        for answer in self.appointment_answer_input_ids.filtered("question_id"):
            value = answer.value_answer_id.name or answer.value_text_box or ""
            if value:
                rows.append(
                    Markup("<li><strong>%s</strong>: %s</li>") % (answer.question_id.name, value)
                )
        if not rows:
            return False
        return Markup("<p>%s</p><ul>%s</ul>") % (
            self.env._("Appointment questions"),
            Markup("").join(rows),
        )

    def _appointment_crm_booking_label(self):
        self.ensure_one()
        return self.name or self.appointment_type_id.name or self.env._("Appointment")

    def _appointment_crm_booking_details(self):
        self.ensure_one()
        parts = [Markup("<p>%s</p>") % self._appointment_crm_booking_label()]
        if self.start:
            parts.append(
                Markup("<p>%s</p>")
                % self.env._(
                    "Scheduled at %s",
                    fields.Datetime.context_timestamp(self, self.start).strftime("%Y-%m-%d %H:%M"),
                )
            )
        if self.location:
            parts.append(Markup("<p>%s</p>") % self.location)
        if self.appointment_booker_id:
            parts.append(
                Markup("<p>%s</p>")
                % (self.env._("Booked by %s", self.appointment_booker_id.display_name))
            )
        return Markup("").join(parts)

    def _appointment_crm_refresh_notes(self):
        for event in self:
            lead = event.appointment_opportunity_id
            if not lead:
                continue
            notes = event._appointment_crm_internal_notes()
            if notes and lead.description != notes:
                lead.sudo().write({"description": notes})

    def _appointment_crm_build_opportunity(self):
        self.ensure_one()
        app_type = self.appointment_type_id
        booker, email, phone = self._appointment_crm_partner_details()
        salesperson = self._appointment_crm_salesperson()
        vals = {
            "name": self.env._("Appointment: %s", app_type.name or self.name or ""),
            "type": "opportunity",
            "contact_name": booker.name or self.name or "",
            "partner_name": booker.parent_id.name if booker and booker.parent_id else False,
            "email_from": email or False,
            "phone": phone or False,
            "description": self._appointment_crm_internal_notes(),
        }
        if salesperson:
            vals["user_id"] = salesperson.id
        if booker and not booker.parent_id and (email or phone):
            vals["partner_id"] = booker.id
        return self.env["crm.lead"].sudo().create(vals)

    def _appointment_crm_log_in_chatter(self, lead):
        self.ensure_one()
        body = self._appointment_crm_booking_details()
        lead.message_post(body=body, subtype_xmlid="mail.mt_note")


class AppointmentAnswerInput(models.Model):
    _inherit = "appointment.answer.input"

    @api.model_create_multi
    def create(self, vals_list):
        inputs = super().create(vals_list)
        inputs.mapped("calendar_event_id").filtered(
            "appointment_opportunity_id"
        )._appointment_crm_refresh_notes()
        return inputs
