# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models

TEMPLATE_DOMAIN = (
    "[('res_model', '=', 'planning.slot'), "
    "'|', ('company_id', '=', False), ('company_id', '=', company_id)]"
)


class FieldServiceSaleProductTemplate(models.Model):
    _inherit = "product.template"

    worksheet_template_id = (
        fields.Many2one(
            comodel_name="worksheet.template",
            string="Worksheet",
            domain=TEMPLATE_DOMAIN,
            compute="_compute_worksheet_template_id",
            store=True,
            readonly=False,
            company_dependent=True,
            check_company=True,
            ondelete="set null",
        )
    )

    @api.depends("planning_enabled")
    def _compute_worksheet_template_id(self):  # clear when planning is disabled
        for product in self:
            if not product.planning_enabled:
                product.worksheet_template_id = False
