# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class CalendarAttendee(models.Model):
    _inherit = "calendar.attendee"

    def _compute_mail_tz(self):
        super()._compute_mail_tz()
        for attendee in self:
            if attendee.event_id.appointment_type_id.appointment_tz:
                attendee.mail_tz = attendee.event_id.appointment_type_id.appointment_tz

    def _send_invitation_emails(self):
        now = fields.Datetime.now()
        appointment_attendees = self.filtered(
            lambda att: (
                att.event_id.appointment_type_id
                and att.event_id.appointment_status in ("booked", "request")
                and att.event_id.start
                and att.event_id.start > now
            )
        )
        regular_attendees = self - appointment_attendees
        if regular_attendees:
            super(CalendarAttendee, regular_attendees)._send_invitation_emails()
        for app_type, group_atts in appointment_attendees.grouped(
            lambda att: att.event_id.appointment_type_id
        ).items():
            template = app_type.booked_mail_template_id
            if template:
                group_atts._notify_attendees(template, force_send=True)


class CalendarAlarm(models.Model):
    _inherit = "calendar.alarm"

    appointment_type_ids = fields.Many2many(
        "appointment.type",
        "appointment_type_calendar_alarm_rel",
        "calendar_alarm_id",
        "appointment_type_id",
        string="Appointments",
    )


class CalendarEventArchiveOrUnlinkWizard(models.TransientModel):
    _inherit = "calendar.event.archive.or.unlink.wizard"

    def _compute_template_id(self):
        super()._compute_template_id()
        fallback = self.env.ref(
            "appointment.appointment_canceled_mail_template",
            raise_if_not_found=False,
        )
        for wizard in self:
            if wizard.calendar_event_id.appointment_type_id:
                wizard.template_id = (
                    wizard.calendar_event_id.appointment_type_id.canceled_mail_template_id
                    or fallback
                )

    def action_send_mail_and_archive(self):
        self.ensure_one()
        self._send_mail()
        return self.with_context(appointment_skip_cancel_mail=True).action_archive()


class CalendarEventMultiArchiveOrUnlinkWizard(models.TransientModel):
    _inherit = "calendar.event.multi.archive.or.unlink.wizard"

    def action_send_mails_and_archive(self):
        self.ensure_one()
        self._send_mails()
        return self.with_context(appointment_skip_cancel_mail=True).action_archive()

    @api.model
    def _send_mails_from_template(self, events_to_notify):
        appointment_events = events_to_notify.filtered("appointment_type_id")
        regular_events = events_to_notify - appointment_events
        if regular_events:
            super()._send_mails_from_template(regular_events)
        fallback = self.env.ref(
            "appointment.appointment_canceled_mail_template",
            raise_if_not_found=False,
        )
        for app_type, evs in appointment_events.grouped("appointment_type_id").items():
            template = app_type.canceled_mail_template_id or fallback
            if template:
                template.send_mail_batch(evs.ids, email_values={"res_id": False})
