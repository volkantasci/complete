# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo import fields as odoo_fields
from odoo import models as odoo_models
from odoo.exceptions import UserError


class DeclarationOverwriteTransient(odoo_models.TransientModel):
    _name = "payroll.overwrite.employee.declaration"
    _description = "Overwrite Posted Employee Declaration"

    declaration_ids = odoo_fields.Many2many(
        "hr.payroll.employee.declaration",
        relation="payroll_overwrite_decl_rel",
        string='Declarations',
        required=True,
    )
    confirmed = odoo_fields.Boolean(
        string='Overwrite already posted declaration PDFs',
        default=False,
    )

    def default_get(self, fields_list):
        defaults = super().default_get(fields_list)
        context = self.env.context
        if (
            context.get("active_model")
            == "hr.payroll.employee.declaration"
        ):
            active_id = context.get("active_id")
            if active_id and "declaration_ids" not in defaults:
                defaults["declaration_ids"] = [
                    Command.link(active_id)
                ]
        return defaults

    def action_confirm(self):
        self.ensure_one()
        if not self.confirmed:
            raise UserError(
                self.env._(
                    'Confirm that the already posted declaration PDFs may be replaced.',
                )
            )
        declarations = self.declaration_ids.sudo()
        declarations.write({"pdf_to_post": True})
        declarations._post_pdf_in_documents()
        return {"type": "ir.actions.act_window_close"}
