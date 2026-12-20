# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from itertools import combinations

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EsgEmissionFactorLine(models.Model,):
    _name = "esg.emission.factor.line"
    _description = "Emission Factor Gas Line"
    _inherit = ["mail.track.mixin"]
    _order = "id"

    esg_emission_factor_id = (fields.Many2one(
        comodel_name="esg.emission.factor",
        string="Emission Factor",
        required=True,
        ondelete="cascade",
        index=True,
    ))
    activity_type_id = fields.Many2one("esg.activity.type", string="Activity Type")
    gas_id = fields.Many2one("esg.gas", string="Gas", required=True, ondelete="restrict")
    quantity = fields.Float(string="Quantity", default=1.0, required=True, digits=(16, 8))
    esg_emissions_value = fields.Float(
        string="Emissions (kgCO2e)",
        compute="_compute_esg_emissions_value",
        store=True,
        digits="Carbon Emissions",
    )

    @api.depends("quantity", "gas_id.global_warming_potential")
    def _compute_esg_emissions_value(self,):
        for line in self:
            gwp = line.gas_id.global_warming_potential or 0
            line.esg_emissions_value = (line.quantity or 0.0) * gwp


class EsgEmissionFactor(models.Model,):
    _name = "esg.emission.factor"
    _description = "Emission Factor"
    _inherit = ["mail.thread"]
    _order = "sequence, id"
    _rec_name = "name"

    name = fields.Char(string="Emission Factor", required=True, tracking=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    code = fields.Char(string="Code", index=True)
    esg_emissions_value = fields.Float(
        string="Emissions (kgCO2e per unit)",
        compute="_compute_esg_emissions_value",
        store=True,
        readonly=False,
        digits="Carbon Emissions",
        tracking=True,
    )
    source_id = fields.Many2one(
        comodel_name="esg.emission.source",
        string="Emission Source",
        required=True,
        index=True,
        ondelete="restrict",
    )
    scope = fields.Selection(related="source_id.scope", store=True, readonly=True)
    company_id = fields.Many2one("res.company", string="Company", index=True)
    valid_from = fields.Date(string="Valid From")
    valid_to = fields.Date(string="Valid To")
    esg_uncertainty_value = fields.Float(string="Uncertainty", digits=(16, 6), default=0.0)
    compute_method = fields.Selection(
        selection=[("physically", "Physical"), ("monetary", "Monetary")],
        string="Compute Method",
        default="physically",
        required=True,
    )
    unit_name = fields.Char(string="Unit", compute="_compute_unit_name")
    database_id = fields.Many2one("esg.database", string="Database")
    gas_line_ids = fields.One2many(
        "esg.emission.factor.line", "esg_emission_factor_id", string="Gas Breakdown"
    )
    assignation_line_ids = fields.One2many(
        "esg.assignation.line", "esg_emission_factor_id", string="Assignation Rules"
    )
    description = fields.Html(string="Description")
    uom_id = fields.Many2one("uom.uom", string="Unit of Measure")
    currency_id = fields.Many2one("res.currency", string="Currency")
    activity_type_ids = fields.Many2many(
        "esg.activity.type",
        string="Activity Types",
        compute="_compute_activity_type_ids",
        store=True,
    )
    account_move_line_ids = fields.One2many(
        "account.move.line", "esg_emission_factor_id", string="Journal Items"
    )
    esg_other_emission_ids = fields.One2many(
        "esg.other.emission", "esg_emission_factor_id", string="Other Emissions"
    )
    nb_linked_emissions = fields.Integer(
        string="Linked Emissions", compute="_compute_nb_linked_emissions"
    )
    region = fields.Char(string="Region")
    country_ids = fields.Many2many(
        "res.country",
        relation="esg_emission_factor_country_rel",
        column1="factor_id",
        column2="country_id",
        string="Countries",
    )
    state_ids = fields.Many2many(
        "res.country.state",
        relation="esg_emission_factor_state_rel",
        column1="factor_id",
        column2="state_id",
        string="States",
    )
    is_user_company_country_included = fields.Boolean(
        string="Matches User Company Country",
        compute="_compute_is_user_company_country_included",
        search="_search_is_user_company_country_included",
    )

    @api.depends("gas_line_ids.esg_emissions_value", "gas_line_ids.quantity")
    def _compute_esg_emissions_value(self,):
        for factor in self:
            if factor.gas_line_ids:
                factor.esg_emissions_value = sum(factor.gas_line_ids.mapped("esg_emissions_value"))
            else:
                factor.esg_emissions_value = factor.esg_emissions_value or 0.0

    @api.depends("compute_method", "uom_id.name", "currency_id.name", "esg_emissions_value")
    def _compute_unit_name(self):
        for factor in self:
            value = f"{factor.esg_emissions_value:.4f} kgCO2e"
            if factor.compute_method == "monetary":
                unit = factor.currency_id.name if factor.currency_id else self.env._("currency")
            else:
                unit = factor.uom_id.name if factor.uom_id else self.env._("unit")
            factor.unit_name = f"{value} / {unit}"

    @api.depends("gas_line_ids.activity_type_id")
    def _compute_activity_type_ids(self,):
        for factor in self:
            factor.activity_type_ids = factor.gas_line_ids.mapped("activity_type_id")

    @api.depends("account_move_line_ids", "esg_other_emission_ids")
    def _compute_nb_linked_emissions(self,):
        for factor in self:
            factor.nb_linked_emissions = len(factor.account_move_line_ids) + len(
                factor.esg_other_emission_ids
            )

    @api.depends("country_ids", "state_ids")
    @api.depends_context("allowed_company_ids")
    def _compute_is_user_company_country_included(self,):
        companies = self.env.companies or self.env.company
        countries = companies.mapped("country_id")
        states = companies.mapped("state_id")
        for factor in self:
            if factor.country_ids and not (factor.country_ids & countries):
                factor.is_user_company_country_included = bool(factor.country_ids & countries)
            elif factor.state_ids and states and not (factor.state_ids & states):
                factor.is_user_company_country_included = bool(factor.state_ids & states)
            else:
                factor.is_user_company_country_included = bool(factor)

    @api.model
    def _search_is_user_company_country_included(self, operator, value,):
        vals = set(value) if isinstance(value, (list, tuple, set)) else {bool(value)}
        if vals == {True, False}:
            return []
        want = (True in vals) if operator in ("=", "==", "in") else (False in vals)
        matching = self.search([]).filtered(
            lambda factor: factor.is_user_company_country_included == want
        )
        return [("id", "in" if want else "not in", matching.ids)]

    def action_open_linked_emissions(self,):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Emissions"),
            "res_model": "esg.carbon." "emission.report",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("esg_emission_factor_id", "=", self.id)],
            "context": {"search_default_emitted": 1},
        }

    def action_open_auto_assignment_wizard(self):
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Assign Emission Factors"),
            "res_model": "factors.auto.assignment.wizard",
            "view_mode": "form",
            "target": "new",
        }


class EsgAssignationLine(models.Model,):
    _name = "esg.assignation.line"
    _description = "Emission Factor Assignation Rule"
    _order = "id"

    esg_emission_factor_id = (fields.Many2one(
        comodel_name="esg.emission.factor",
        string="Emission Factor",
        required=True,
        ondelete="cascade",
        index=True,
    ))
    account_id = fields.Many2one(
        "account.account",
        string="Account",
        domain=(
            "[('account_type', 'in', "
            "('expense', 'expense_other', 'expense_direct_cost', 'asset_fixed'))]"
        ),
        index=True,
    )
    partner_id = fields.Many2one("res.partner", string="Partner", index=True)
    product_id = fields.Many2one("product.product", string="Product", index=True)
    product_category_id = fields.Many2one("product.category", string="Product Category", index=True)

    _at_least_one_criterion = models.Constraint(
        "CHECK(account_id IS NOT NULL OR partner_id IS NOT NULL "
        "OR product_id IS NOT NULL OR product_category_id IS NOT NULL)",
        "An assignation rule must specify at least one matching criterion.",
    )
    _unique_assignment = models.UniqueIndex(
        "(COALESCE(product_id, 0), COALESCE(product_category_id, 0), "
        "COALESCE(partner_id, 0), COALESCE(account_id, 0))",
        "An assignation rule already exists for this combination of criteria.",
    )

    @api.constrains(
        "account_id", "partner_id", "product_id", "product_category_id", "esg_emission_factor_id"
    )
    def _check_unique_rule_and_keys(self):
        for rule in self:
            if not any(
                [rule.account_id, rule.partner_id, rule.product_id, rule.product_category_id]
            ):
                raise ValidationError(
                    self.env._("An assignation rule needs at least one matching criterion.")
                )
            if (
                rule.account_id
                and rule.account_id.account_type
                not in ("expense", "expense_other", "expense_direct_cost", "asset_fixed")
            ):
                raise ValidationError(
                    self.env._(
                        "Assignation rules can only target expense, direct-cost, "
                        "other-expense, or fixed-asset accounts."
                    )
                )
            duplicate = self.search(
                [
                    ("id", "!=", rule.id),
                    ("account_id", "=", rule.account_id.id or False),
                    ("partner_id", "=", rule.partner_id.id or False),
                    ("product_id", "=", rule.product_id.id or False),
                    ("product_category_id", "=", rule.product_category_id.id or False),
                ],
                limit=1,
            )
            if duplicate:
                raise ValidationError(
                    self.env._(
                        "An assignation rule already exists for this combination of product, "
                        "category, partner, and account."
                    )
                )

    def _rule_key_values(self):
        self.ensure_one()
        return {
            "account_id": self.account_id.id or False,
            "partner_id": self.partner_id.id or False,
            "product_id": self.product_id.id or False,
            "product_category_id": self.product_category_id.id or False,
        }

    @api.model
    def _line_key_values(self, line):
        product = line.product_id
        return {
            "account_id": line.account_id.id or False,
            "partner_id": line.partner_id.id or line.move_id.partner_id.id or False,
            "product_id": product.id or False,
            "product_category_id": product.categ_id.id or False,
        }

    @api.model
    def _get_matching_factor_for_line(self, line):
        keys = self._line_key_values(line)
        dimensions = ("account_id", "partner_id", "product_category_id", "product_id")
        present = [dim for dim in dimensions if keys.get(dim)]
        line_date = line.date or fields.Date.context_today(line)
        for size in range(len(present), 0, -1):
            for subset in combinations(present, size):
                domain = []
                for dim in dimensions:
                    if dim in subset:
                        domain.append((dim, "=", keys[dim]))
                    else:
                        domain.append((dim, "=", False))
                domain.extend(
                    [
                        ("esg_emission_factor_id.active", "=", True),
                        "|",
                        ("esg_emission_factor_id.company_id", "=", False),
                        ("esg_emission_factor_id.company_id", "=", line.company_id.id),
                        "|",
                        ("esg_emission_factor_id.valid_from", "=", False),
                        ("esg_emission_factor_id.valid_from", "<=", line_date),
                        "|",
                        ("esg_emission_factor_id.valid_to", "=", False),
                        ("esg_emission_factor_id.valid_to", ">=", line_date),
                    ]
                )
                rule = self.search(domain, order="id", limit=1)
                if rule:
                    return rule.esg_emission_factor_id
        return self.env["esg.emission.factor"]

    @api.model
    def _ensure_rule_for_keys(self, keys, factor):
        domain = [
            ("account_id", "=", keys.get("account_id") or False),
            ("partner_id", "=", keys.get("partner_id") or False),
            ("product_id", "=", keys.get("product_id") or False),
            ("product_category_id", "=", keys.get("product_category_id") or False),
        ]
        existing = self.search(domain)
        conflicting = existing.filtered(lambda rule: rule.esg_emission_factor_id != factor)
        if conflicting:
            conflicting.unlink()
        same = existing.filtered(lambda rule: rule.esg_emission_factor_id == factor)
        if same:
            return same[:1]
        vals = dict(keys)
        vals["esg_emission_factor_id"] = factor.id
        return self.create(vals)

    @api.model
    def _auto_learn_from_line(self, line, factor):
        keys = self._line_key_values(line)
        present = [key for key, value in keys.items() if value]
        missing = 4 - len(present)
        threshold = 1 + missing
        domain = [
            ("esg_emission_factor_id", "=", factor.id),
            (
                "account_id.account_type",
                "in",
                ("expense", "expense_other", "expense_direct_cost", "asset_fixed"),
            ),
        ]
        for key in present:
            domain.append((key, "=", keys[key]))
        occurrences = self.env["account.move.line"].search_count(domain)
        if occurrences >= threshold:
            self._ensure_rule_for_keys(keys, factor)
        else:
            exact_domain = [
                ("account_id", "=", keys.get("account_id") or False),
                ("partner_id", "=", keys.get("partner_id") or False),
                ("product_id", "=", keys.get("product_id") or False),
                ("product_category_id", "=", keys.get("product_category_id") or False),
            ]
            self.search(exact_domain).filtered(
                lambda rule: rule.esg_emission_factor_id != factor
            ).unlink()
