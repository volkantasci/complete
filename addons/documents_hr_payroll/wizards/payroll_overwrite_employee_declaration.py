# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo import fields as odoo_fields  # doc-pay
from odoo import models as odoo_models  # doc-pay
from odoo.exceptions import UserError  # doc-pay


class DeclarationOverwriteTransient(odoo_models.TransientModel):  # doc-pay
    _name = "payroll.overwrite.employee.declaration"  # doc-pay
    _description = "Overwrite Posted Employee Declaration"  # doc-pay

    declaration_ids = odoo_fields.Many2many(  # doc-pay
        "hr.payroll.employee.declaration",  # doc-pay
        relation="payroll_overwrite_decl_rel",  # doc-pay
        string='Declarations',
        required=True,
    )
    confirmed = odoo_fields.Boolean(  # doc-pay
        string='Overwrite already posted declaration PDFs',  # doc-pay
        default=False,
    )

    def default_get(self, fields_list):  # doc-pay
        defaults = super().default_get(fields_list)  # doc-pay
        context = self.env.context
        if (
            context.get("active_model")
            == "hr.payroll.employee.declaration"  # doc-pay
        ):
            active_id = context.get("active_id")  # doc-pay
            if active_id and "declaration_ids" not in defaults:  # doc-pay
                defaults["declaration_ids"] = [  # doc-pay
                    Command.link(active_id)
                ]
        return defaults

    def action_confirm(self):
        self.ensure_one()
        if not self.confirmed:
            raise UserError(
                self.env._(
                    'Confirm that the already posted declaration PDFs may be replaced.',  # doc-pay
                )
            )
        declarations = self.declaration_ids.sudo()  # doc-pay
        declarations.write({"pdf_to_post": True})  # doc-pay
        declarations._post_pdf_in_documents()  # doc-pay
        return {"type": "ir.actions.act_window_close"}  # doc-pay
