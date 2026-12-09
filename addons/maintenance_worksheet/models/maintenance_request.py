# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models

MAINT_PROP_DEF = "worksheet_template_id.worksheet_properties_definition"
MAINT_TEMPLATE_DOMAIN = (
    "[('res_model', '=', 'maintenance.request'), "
    "'|', ('company_id', '=', False), ('company_id', '=', company_id)]"
)


class MaintWsRequest(models.Model):
    _inherit = "maintenance.request"

    worksheet_template_id = fields.Many2one(
        "worksheet.template", "Worksheet Template", domain=MAINT_TEMPLATE_DOMAIN, index=True
    )
    worksheet_properties = fields.Properties(
        "Worksheet Properties", definition=MAINT_PROP_DEF, copy=True
    )
    currency_id = fields.Many2one(
        "res.currency", "Currency", related="worksheet_template_id.currency_id"
    )

    def _get_props_formatted(self):
        req = self.ensure_one() or self
        tpl = req.worksheet_template_id
        return tpl._read_formatted_properties(req) if tpl else []
