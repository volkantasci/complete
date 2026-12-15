# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo.fields import Domain


class FieldServiceSaleWorksheetSlot(models.Model):
    _inherit = "planning.slot"

    def _domain_worksheet_template_id(self):  # resolves template from the sale line
        self.ensure_one()
        template = False
        sale_line = self.env.context.get("default_sale_line_id")
        if sale_line:
            line = self.env["sale.order.line"].browse(int(sale_line)).exists()
            template = line.product_id.product_tmpl_id.with_company(
                line.company_id
            ).worksheet_template_id
        if not template and hasattr(self, "sale_line_id") and self.sale_line_id:
            template = self.sale_line_id.product_id.product_tmpl_id.with_company(
                self.company_id
            ).worksheet_template_id
        return [("id", "=", template.id)] if template else [("res_model", "=", "planning.slot")]

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if "worksheet_template_id" in fields_list and not res.get("worksheet_template_id"):
            sale_line = res.get("sale_line_id") or self.env.context.get("default_sale_line_id")
            if sale_line:
                line = self.env["sale.order.line"].browse(int(sale_line)).exists()
                template = line.product_id.product_tmpl_id.with_company(
                    line.order_id.company_id or self.env.company
                ).worksheet_template_id
                if template:
                    res["worksheet_template_id"] = template.id
        return res

    def _get_is_intervention_report_available_domain(
        self,
    ):
        worksheet_domain = self.env["planning.slot"]._get_worksheet_report_available_domain()
        return Domain.OR(
            [
                Domain(worksheet_domain),
                Domain(super()._get_is_intervention_report_available_domain()),
            ]
        )

    @api.model
    def _get_worksheet_report_available_domain(self):
        return [("worksheet_template_id", "!=", False)]
