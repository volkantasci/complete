# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models

from .account_account import ESG_VALID_ACCOUNT_TYPES


class AccountMoveLineEsg(models.Model):
    _inherit = "account.move.line"

    esg_emission_factor_id = (fields.Many2one(
        "esg.emission.factor",
        string="Emission Factor",
        copy=True,
        index=True,
        ondelete="set null",
    ))
    esg_emission_multiplicator = fields.Float(
        string="Emission Multiplicator",
        compute="_compute_esg_emission_multiplicator",
        store=True,
        digits="Carbon Emissions",
    )
    esg_emissions_value = fields.Float(
        string="Emissions (kgCO2e)",
        compute="_compute_esg_emissions",
        store=True,
        digits="Carbon Emissions",
    )
    esg_uncertainty_value = fields.Float(
        string="Uncertainty %",
        related="esg_emission_factor_id.esg_uncertainty_value",
        store=True,
        readonly=True,
    )
    esg_uncertainty_absolute_value = fields.Float(
        string="Uncertainty (kgCO2e)",
        compute="_compute_esg_emissions",
        store=True,
        digits="Carbon Emissions",
    )

    @api.depends(
        "esg_emission_factor_id",
        "esg_emission_factor_id.compute_method",
        "esg_emission_factor_id.uom_id",
        "esg_emission_factor_id.currency_id",
        "quantity",
        "price_subtotal",
        "product_uom_id",
        "currency_id",
        "company_id",
        "date",
        "move_id.move_type",
    )
    def _compute_esg_emission_multiplicator(self,):
        for line in self:
            factor = line.esg_emission_factor_id
            if not factor:
                line.esg_emission_multiplicator = 0.0
                continue
            sign = -1.0 if line.move_id.move_type == "in_refund" else 1.0
            if factor.compute_method == "monetary":
                amount = abs(line.price_subtotal or 0.0)
                target_currency = factor.currency_id or line.currency_id or line.company_currency_id
                source_currency = line.currency_id or line.company_currency_id
                if (
                    source_currency
                    and target_currency
                    and source_currency != target_currency
                    and line.company_id
                    and line.date
                ):
                    amount = source_currency._convert(
                        amount,
                        target_currency,
                        line.company_id,
                        line.date,
                        round=False,
                    )
                line.esg_emission_multiplicator = sign * amount
            else:
                qty = abs(line.quantity or 0.0)
                source_uom = line.product_uom_id
                target_uom = factor.uom_id
                if source_uom and target_uom and source_uom != target_uom:
                    qty = source_uom._compute_quantity(qty, target_uom, round=False)
                line.esg_emission_multiplicator = sign * qty

    @api.depends(
        "esg_emission_factor_id.esg_emissions_value",
        "esg_emission_multiplicator",
        "esg_emission_factor_id.esg_uncertainty_value",
    )
    def _compute_esg_emissions(self):
        for line in self:
            factor = line.esg_emission_factor_id
            total = (factor.esg_emissions_value or 0.0) * (
                line.esg_emission_multiplicator or 0.0
            )
            line.esg_emissions_value = total
            line.esg_uncertainty_absolute_value = total * (
                factor.esg_uncertainty_value or 0.0
            )

    def _assign_factors_to_move_lines(self, replace_previous_factors=False):
        lines = self.sudo()
        eligible = lines.filtered(
            lambda line: (
                line.account_id
                and line.account_id.account_type in ESG_VALID_ACCOUNT_TYPES
                and line.display_type not in ("line_section", "line_subsection", "line_note")
            )
        )
        Rule = lines.env["esg.assignation.line"]
        for line in eligible:
            if line.esg_emission_factor_id and not replace_previous_factors:
                continue
            factor = Rule._get_matching_factor_for_line(line)
            if factor and factor != line.esg_emission_factor_id:
                line.with_context(esg_skip_rule_learning=True).write(
                    {"esg_emission_factor_id": factor.id}
                )
        return True

    @api.model_create_multi
    def create(self, vals_list):
        return super().create(vals_list)

    def write(self, vals):
        old_factors = {}
        if "esg_emission_factor_id" in vals:
            old_factors = {
                line.id: line.esg_emission_factor_id.id or False for line in self
            }
        result = super().write(vals)
        if (
            "esg_emission_factor_id" in vals
            and not self.env.context.get("esg_skip_rule_learning")
        ):
            Rule = self.env["esg.assignation.line"]
            for line in self:
                factor = line.esg_emission_factor_id
                if (
                    factor
                    and factor.id != old_factors.get(line.id)
                    and line.account_id
                    and line.account_id.account_type in ESG_VALID_ACCOUNT_TYPES
                    and line.display_type not in ("line_section", "line_subsection", "line_note")
                ):
                    Rule._auto_learn_from_line(line, factor)
        return result
