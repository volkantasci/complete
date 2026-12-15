# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models

TEMPLATE_DOMAIN = (
    "[('res_model', '=', 'planning.slot'), "
    "'|', ('company_id', '=', False), ('company_id', '=', company_id)]"
)


class FieldServiceWorksheetShiftTemplate(models.Model):
    _inherit = "planning.slot.template"

    worksheet_template_id = fields.Many2one(  # shift template worksheet
        comodel_name="worksheet.template",
        string="Worksheet Template",
        domain=TEMPLATE_DOMAIN,
        check_company=True,
        index=True,
        ondelete="set null",
    )

    @api.depends("worksheet_template_id")
    def _eval_template_company(self):
        super()._eval_template_company()
        for tpl in self:
            if not tpl.company_id and tpl.worksheet_template_id:
                tpl.company_id = tpl.worksheet_template_id.company_id
