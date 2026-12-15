# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models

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
