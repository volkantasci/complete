# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo import fields as odoo_fields


class ProductTemplate(models.Model):
    _inherit = "product.template"

    intrastat_code_id = odoo_fields.Many2one(
        "account.intrastat.code",
        "Intrastat Code",
        index="btree_not_null",
    )
    intrastat_supplementary_unit = odoo_fields.Char(
        "Intrastat Supplementary Unit",
        compute="_compute_intrastat_supplementary_unit",
    )
    intrastat_supplementary_unit_amount = odoo_fields.Float(
        "Intrastat Supplementary Unit Amount",
        default=1.0,
    )
    intrastat_origin_country_id = odoo_fields.Many2one("res.country", "Country of Origin")
    valid_intrastat_code_ids = odoo_fields.Many2many(
        "account.intrastat.code",
        compute="_compute_valid_intrastat_code_ids",
    )
    intrastat_code_domain = odoo_fields.Json(
        "Intrastat Code Domain", compute="_compute_intrastat_code_domain"
    )

    @api.depends("intrastat_code_id.supplementary_unit")
    def _compute_intrastat_supplementary_unit(self):
        for record in self:
            record.intrastat_supplementary_unit = record.intrastat_code_id.supplementary_unit or ""

    @api.depends_context("tz")
    def _compute_valid_intrastat_code_ids(
        self,
    ):
        today = odoo_fields.Date.context_today(self)
        codes = self.env["account.intrastat.code"].search(
            [
                ("active", "=", True),
                ("type", "in", ["commodity", "service"]),
                "|",
                ("start_date", "=", False),
                ("start_date", "<=", today),
                "|",
                ("expiry_date", "=", False),
                ("expiry_date", ">", today),
            ]
        )
        for record in self:
            record.valid_intrastat_code_ids = codes

    @api.depends_context("tz")
    def _compute_intrastat_code_domain(
        self,
    ):
        for record in self:
            record.intrastat_code_domain = [("id", "in", record.valid_intrastat_code_ids.ids)]

    @api.onchange("intrastat_code_id")
    def _onchange_intrastat_code_id(self):
        result = self._check_active_intrastat_code()
        return result

    def _check_active_intrastat_code(
        self,
    ):
        for record in self:
            code = record.intrastat_code_id
            if not code:
                continue
            if code.type not in ("commodity", "service"):
                return {
                    "warning": {
                        "title": self.env._("Unsupported Intrastat code"),
                        "message": self.env._("Select a commodity or service code for a product."),
                    }
                }
            if not code._is_valid_today():
                return {
                    "warning": {
                        "title": self.env._("Intrastat code outside its validity period"),
                        "message": self.env._(
                            "The selected code is inactive or outside its start and expiry dates."
                        ),
                    }
                }
        return None


class ProductProduct(models.Model):
    _inherit = "product.product"

    def _check_active_intrastat_code(
        self,
    ):
        self.ensure_one()
        tmpl = self.product_tmpl_id
        return tmpl._check_active_intrastat_code()

    @api.onchange("intrastat_code_id")
    def _onchange_intrastat_code_id(self):
        result = self._check_active_intrastat_code()
        return result
