# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class EsgOtherEmission(models.Model,):
    _name = "esg.other.emission"
    _description = "Other Carbon Emission"
    _order = "date desc, id desc"

    name = fields.Char(string="Description", required=True)
    company_id = fields.Many2one(
        "res.company", string="Company", required=True, default=lambda self: self.env.company
    )
    date = fields.Date(string="Start Date", required=True, default=fields.Date.context_today)
    date_end = fields.Date(string="End Date")
    esg_emission_factor_id = (fields.Many2one(
        "esg.emission.factor",
        string="Emission Factor",
        required=True,
        ondelete="restrict",
        index=True,
    ))
    note = fields.Text(string="Notes")
    quantity = fields.Integer(string="Quantity", default=1, required=True)
    uom_id = fields.Many2one(
        "uom.uom",
        string="Unit of Measure",
        compute="_compute_uom_currency",
        store=True,
        readonly=False,
    )
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        compute="_compute_uom_currency",
        store=True,
        readonly=False,
    )
    compute_method = fields.Selection(
        related="esg_emission_factor_id.compute_method", store=True, readonly=True
    )
    esg_uncertainty_value = fields.Float(
        related="esg_emission_factor_id.esg_uncertainty_value", store=True, readonly=True
    )
    esg_emission_multiplicator = fields.Float(
        string="Multiplicator", compute="_compute_multiplicator", store=True
    )
    esg_emissions_value = fields.Float(
        string="Emissions (kgCO2e)",
        compute="_compute_emissions",
        store=True,
        digits="Carbon Emissions",
    )
    esg_uncertainty_absolute_value = fields.Float(
        string="Uncertainty (kgCO2e)",
        compute="_compute_emissions",
        store=True,
        digits="Carbon Emissions",
    )

    @api.depends(
        "esg_emission_factor_id",
        "esg_emission_factor_id.uom_id",
        "esg_emission_factor_id.currency_id",
    )
    def _compute_uom_currency(self):
        for emission in self:
            factor = emission.esg_emission_factor_id
            if factor:
                if factor.uom_id:
                    emission.uom_id = factor.uom_id
                if factor.currency_id:
                    emission.currency_id = factor.currency_id
                elif not emission.currency_id:
                    emission.currency_id = (
                        emission.company_id.currency_id or self.env.company.currency_id
                    )

    @api.depends(
        "quantity",
        "date",
        "company_id",
        "uom_id",
        "currency_id",
        "esg_emission_factor_id",
        "esg_emission_factor_id.compute_method",
        "esg_emission_factor_id.uom_id",
        "esg_emission_factor_id.currency_id",
    )
    def _compute_multiplicator(self):
        for emission in self:
            factor = emission.esg_emission_factor_id
            quantity = emission.quantity or 0
            if not factor:
                emission.esg_emission_multiplicator = 0.0
                continue
            if factor.compute_method == "monetary":
                amount = float(quantity)
                source_currency = emission.currency_id or emission.company_id.currency_id
                target_currency = factor.currency_id or source_currency
                if source_currency and target_currency and source_currency != target_currency:
                    amount = source_currency._convert(
                        amount,
                        target_currency,
                        emission.company_id or self.env.company,
                        emission.date or fields.Date.context_today(emission),
                        round=False,
                    )
                emission.esg_emission_multiplicator = amount
            else:
                qty = float(quantity)
                source_uom = emission.uom_id
                target_uom = factor.uom_id
                if source_uom and target_uom and source_uom != target_uom:
                    qty = source_uom._compute_quantity(qty, target_uom, round=False)
                emission.esg_emission_multiplicator = qty

    @api.depends(
        "esg_emission_factor_id.esg_emissions_value",
        "esg_emission_multiplicator",
        "esg_uncertainty_value",
    )
    def _compute_emissions(self):
        for emission in self:
            factor = emission.esg_emission_factor_id
            total = (factor.esg_emissions_value or 0.0) * (
                emission.esg_emission_multiplicator or 0.0
            )
            emission.esg_emissions_value = total
            emission.esg_uncertainty_absolute_value = total * (
                emission.esg_uncertainty_value or 0.0
            )
