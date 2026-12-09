# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class MaintWsRequest(models.Model):
    _inherit = "maintenance.request"

    worksheet_template_id = fields.Many2one(
        comodel_name="worksheet.template",
        string="Worksheet Template",
        index=True,
        domain=(
            "[('res_model', '=', 'maintenance.request'), "
            "'|', ('company_id', '=', False), ('company_id', '=', company_id)]"
        ),
    )
    worksheet_properties = fields.Properties(
        string="Worksheet Properties",
        definition="worksheet_template_id.worksheet_properties_definition",
        copy=True,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="worksheet_template_id.currency_id",
        string="Currency",
    )

    def _get_props_formatted(self):
        self.ensure_one()
        if not self.worksheet_template_id:
            return []
        return self.worksheet_template_id._read_formatted_properties(self)
