# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class AppointmentType(models.Model):
    _name = "appointment.type"
    _inherit = ["appointment.type"]

    invitation_label = fields.Char(
        string="Invitation Label",
        help="Short label shown to applicants on the private interview scheduling page.",
    )

    @api.model
    def _hr_recruitment_interviewer_type(self, user):
        """Return the private interview type of ``user``, creating it if needed."""
        app_type = self.sudo().search(
            [
                ("category", "=", "anytime"),
                ("staff_user_ids", "in", [user.id]),
                ("active", "=", True),
            ],
            limit=1,
        )
        if app_type:
            return app_type
        return self.sudo().create(
            {
                "name": self.env._("%(user)s - Interview Availability", user=user.name),
                "category": "anytime",
                "schedule_based_on": "users",
                "staff_user_ids": [(6, 0, [user.id])],
                "responsible_id": user.id,
                "appointment_tz": user.tz or "UTC",
                "appointment_duration": 1.0,
                "slot_creation_interval": 0.5,
                "is_published": False,
                "invitation_label": self.env._("Interview"),
            }
        )
