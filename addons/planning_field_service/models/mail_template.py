# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class FieldServiceMailTemplate(models.Model):
    _inherit = "mail.template"

    def action_archive(self):
        templates = self.filtered("active")
        res = super().action_archive()
        for template in templates:
            self.env["res.company"].sudo().search(
                [("field_service_confirmation_mail_template_id", "=", template.id)]
            ).write({"field_service_confirmation_mail_template_id": False})
            param = (
                self.env["ir.config_parameter"]
                .sudo()
                .search(
                    [
                        (
                            "key",
                            "=",
                            "planning_field_service.rating_shift_request_mail_template_id",
                        ),
                        ("value", "=", str(template.id)),
                    ]
                )
            )
            if param:
                param.unlink()
        return res

    def unlink(self):
        ids = self.ids
        res = super().unlink()
        self.env["res.company"].sudo().search(
            [("field_service_confirmation_mail_template_id", "in", ids)]
        ).write({"field_service_confirmation_mail_template_id": False})
        params = (
            self.env["ir.config_parameter"]
            .sudo()
            .search([("key", "=", "planning_field_service.rating_shift_request_mail_template_id")])
        )
        for param in params:
            if param.value and param.value.isdigit() and int(param.value) in ids:
                param.unlink()
        return res
