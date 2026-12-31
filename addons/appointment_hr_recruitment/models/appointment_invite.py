# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class AppointmentInvite(models.Model):
    _name = "appointment.invite"
    _inherit = ["appointment.invite"]

    applicant_id = fields.Many2one(
        "hr.applicant",
        string="Applicant",
        index="btree_not_null",
        ondelete="cascade",
        copy=False,
    )
