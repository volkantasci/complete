# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models

PARAM_KEY = "planning_field_service.rating_shift_request_mail_template_id"


class FieldServiceResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    field_service_confirmation_email = fields.Boolean(
        string="Confirmation Email",
        related="company_id.field_service_confirmation_email",
        readonly=False,
    )
    field_service_confirmation_mail_template_id = fields.Many2one(
        comodel_name="mail.template",
        string="Confirmation Email Template",
        related="company_id.field_service_confirmation_mail_template_id",
        readonly=False,
    )
    rating_shift_request_mail_template_id = fields.Many2one(
        comodel_name="mail.template",
        string="Rating Email Template",
    )

    @api.model
    def get_values(self):
        values = super().get_values()
        template_id = self.env["ir.config_parameter"].sudo().get_int(PARAM_KEY, 0) or False
        values["rating_shift_request_mail_template_id"] = template_id
        return values

    def set_values(self):
        super().set_values()
        for settings in self:
            template = settings.rating_shift_request_mail_template_id
            self.env["ir.config_parameter"].sudo().set_str(
                PARAM_KEY,
                str(template.id) if template else False,
            )
