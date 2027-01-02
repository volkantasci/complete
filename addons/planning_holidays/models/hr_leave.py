# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class HrLeave(models.Model):
    _inherit = 'hr.leave'

    def _validate_leave_request(self):
        result = super()._validate_leave_request()
        self._planning_notify_time_off_approved()
        return result

    def _planning_notify_time_off_approved(self):
        """Note the approved time off on the overlapping planning shifts.

        Mirrors the documented behaviour: every shift the approved time off
        overlaps gets a note telling the planner to reassign it or make it an
        open shift. The note is posted only when the shift has a chatter
        (``mail.thread`` is brought in by ``planning_field_service``); without it
        the overlap is still flagged by ``on_time_off``/``time_off_warning``.
        """
        leave_employees = self.filtered('employee_id')
        if not leave_employees:
            return
        Slot = self.env['planning.slot'].sudo()
        if not hasattr(Slot, 'message_post'):
            return
        employee_ids = leave_employees.employee_id.ids
        slots = Slot.search([
            ('resource_ids.employee_id', 'in', employee_ids),
            ('start_datetime', '<', max(leave_employees.mapped('date_to'))),
            ('end_datetime', '>', min(leave_employees.mapped('date_from'))),
        ])
        for leave in leave_employees:
            leave_type = leave.work_entry_type_id.name or self.env._('Time Off')
            for slot in slots:
                if leave.employee_id not in slot.employee_ids:
                    continue
                if not (
                    leave.date_from < slot.end_datetime
                    and leave.date_to > slot.start_datetime
                ):
                    continue
                slot.sudo().message_post(
                    body=self.env._(
                        "%(name)s's %(leave_type)s was approved and overlaps this shift. "
                        "Reassign it or turn it into an open shift.",
                        name=leave.employee_id.name,
                        leave_type=leave_type,
                    ),
                    subtype_xmlid='mail.mt_note',
                )
