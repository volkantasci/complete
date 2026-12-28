# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, models
from odoo.exceptions import UserError

PARAM_KEY = "planning_field_service.rating_shift_request_mail_template_id"


def _reset_confirmation_companies(env, template_ids):
    env["res.company"].sudo().search(
        [("field_service_confirmation_mail_template_id", "in", template_ids)]
    ).write(
        {
            "field_service_confirmation_mail_template_id": False,
            "field_service_confirmation_email": False,
        }
    )


def _is_configured_rating_template(env, template_ids):
    value = env["ir.config_parameter"].sudo().get_str(PARAM_KEY, "")
    return bool(value and value.isdigit() and int(value) in template_ids)


class FieldServiceMailTemplate(models.Model):
    _inherit = "mail.template"

    def action_archive(self):
        templates = self.filtered("active")
        res = super().action_archive()
        for template in templates:
            _reset_confirmation_companies(self.env, [template.id])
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
        if _is_configured_rating_template(self.env, ids):
            raise UserError(
                _(
                    "This template is configured for customer rating requests. "
                    "Choose another template or disable the feature before deleting it."
                )
            )
        res = super().unlink()
        _reset_confirmation_companies(self.env, ids)
        params = (
            self.env["ir.config_parameter"]
            .sudo()
            .search([("key", "=", "planning_field_service.rating_shift_request_mail_template_id")])
        )
        for param in params:
            if param.value and param.value.isdigit() and int(param.value) in ids:
                param.unlink()
        return res
