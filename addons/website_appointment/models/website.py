# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class Website(models.Model):
    _inherit = "website"

    appointment_website_menu_id = fields.Many2one(
        "website.menu",
        string="Appointments Menu",
        ondelete="set null",
        copy=False,
    )
