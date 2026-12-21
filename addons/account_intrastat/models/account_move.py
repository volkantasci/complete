# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo import fields as odoo_fields


class AccountMove(models.Model):
    _inherit = "account.move"

    intrastat_transport_mode_id = odoo_fields.Many2one(
        "account.intrastat.code",
        "Intrastat Transport Mode",
        domain=[("type", "=", "transport")],
        copy=False,
    )
    intrastat_country_id = odoo_fields.Many2one(
        "res.country",
        "Intrastat Country",
        compute="_compute_intrastat_country_id",
        store=True,
        readonly=False,
        copy=False,
    )

    @api.depends(
        "partner_id",
        "partner_shipping_id",
        "move_type",
        "company_id",
        "company_id.account_fiscal_country_id",
    )
    def _compute_intrastat_country_id(
        self,
    ):
        group = self.env.ref("account.intrastat", raise_if_not_found=False)
        group_countries = group.country_ids if group else self.env["res.country"]
        for move in self:
            country = False
            if move.move_type in ("out_invoice", "out_refund", "in_invoice", "in_refund"):
                partner = (
                    move.partner_shipping_id
                    if move.move_type in ("out_invoice", "out_refund")
                    else move.partner_id
                ) or move.partner_id
                candidate = partner.country_id if partner else False
                fiscal = move.company_id.account_fiscal_country_id
                if (
                    candidate
                    and fiscal
                    and fiscal in group_countries
                    and candidate in group_countries
                    and candidate != fiscal
                ):
                    country = candidate
            move.intrastat_country_id = country


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    intrastat_transaction_id = odoo_fields.Many2one(
        "account.intrastat.code",
        "Intrastat Transaction Code",
        compute="_compute_intrastat_transaction_id",
        store=True,
        readonly=False,
        domain=[("type", "=", "transaction")],
        copy=False,
    )
    intrastat_product_origin_country_id = odoo_fields.Many2one(
        "res.country",
        "Product Country of Origin",
        compute="_compute_intrastat_product_origin_country_id",
        store=True,
        readonly=False,
        copy=False,
    )

    @api.depends("move_id.move_type", "company_id")
    def _compute_intrastat_transaction_id(
        self,
    ):
        for line in self:
            move = line.move_id
            company = line.company_id or move.company_id or self.env.company
            if move.move_type in ("out_refund", "in_refund"):
                line.intrastat_transaction_id = company.intrastat_default_refund_transaction_code_id
            elif move.move_type in ("out_invoice", "in_invoice"):
                line.intrastat_transaction_id = (
                    company.intrastat_default_invoice_transaction_code_id
                )
            else:
                line.intrastat_transaction_id = False

    @api.depends("product_id.intrastat_origin_country_id")
    def _compute_intrastat_product_origin_country_id(self):
        for line in self:
            line.intrastat_product_origin_country_id = line.product_id.intrastat_origin_country_id

    def _get_lock_date_protected_fields(self):
        result = super()._get_lock_date_protected_fields()
        for key in ("tax", "fiscal"):
            fields_list = list(result.get(key) or [])
            for name in ("intrastat_transaction_id", "intrastat_product_origin_country_id"):
                if name not in fields_list:
                    fields_list.append(name)
            result[key] = fields_list
        return result
