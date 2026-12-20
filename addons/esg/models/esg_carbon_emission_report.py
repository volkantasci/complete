# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import UserError


class EsgCarbonEmissionReport(models.Model,):
    _name = "esg.carbon.emission.report"
    _description = "Carbon Emissions Register"
    _auto = False
    _rec_name = "name"
    _order = "date desc, id desc"

    date = fields.Date(readonly=True, string="Date")
    date_end = fields.Date(string="End Date", readonly=True)
    esg_emission_factor_id = (fields.Many2one(
        "esg.emission.factor", string="Emission Factor", readonly=True
    ))
    move_id = fields.Many2one("account.move", string="Journal Entry", readonly=True)
    name = fields.Char(string="Description", readonly=True)
    note = fields.Text(string="Notes", readonly=True)
    quantity = fields.Float(string="Quantity", readonly=True)
    esg_emissions_value = fields.Float(
        string="Emissions (kgCO2e)", readonly=True, digits="Carbon Emissions"
    )
    esg_uncertainty_absolute_value = fields.Float(
        string="Uncertainty (kgCO2e)", readonly=True, digits="Carbon Emissions"
    )
    esg_emissions_value_t = fields.Float(
        string="Emissions (tCO2e)", readonly=True, digits="Carbon Emissions"
    )
    esg_uncertainty_value = fields.Float(string="Uncertainty %", readonly=True)
    partner_id = fields.Many2one("res.partner", string="Partner", readonly=True)
    product_id = fields.Many2one("product.product", string="Product", readonly=True)
    product_category_id = fields.Many2one(
        "product.category", string="Product Category", readonly=True
    )
    source_id = fields.Many2one("esg.emission.source", string="Emission Source", readonly=True)
    scope = fields.Selection(
        selection=[
            ("direct", "Scope 1: Direct"),
            ("indirect", "Scope 2: Indirect"),
            ("indirect_others", "Scope 3: Others Indirect"),
        ],
        string="Scope",
        readonly=True,
    )
    uom_id = fields.Many2one("uom.uom", string="Unit of Measure", readonly=True)
    currency_id = fields.Many2one("res.currency", string="Currency", readonly=True)
    compute_method = fields.Selection(
        selection=[("physically", "Physical"), ("monetary", "Monetary")],
        string="Compute Method",
        readonly=True,
    )
    price_subtotal = fields.Float(string="Amount", readonly=True)
    database_id = fields.Many2one("esg.database", string="Database", readonly=True)
    company_id = fields.Many2one("res.company", string="Company", readonly=True)
    account_id = fields.Many2one("account.account", string="Account", readonly=True)
    esg_emission_multiplicator = fields.Float(string="Multiplicator", readonly=True)
    activity_type_ids = fields.Many2many(
        "esg.activity.type",
        string="Activity Types",
        compute="_compute_activity_type_ids",
    )

    def init(self):
        self.env.registry.post_init(self._create_carbon_view, self.env.cr)

    @api.model
    def _create_carbon_view(self, cr):
        cr.execute(
            """
            CREATE OR REPLACE VIEW esg_carbon_emission_report AS
            SELECT
                oe.id::integer AS id,
                oe.date AS date,
                oe.date_end AS date_end,
                (oe.esg_emission_factor_id) AS esg_emission_factor_id,
                NULL::integer AS move_id,
                oe.name::text AS name,
                oe.note AS note,
                oe.quantity::double precision AS quantity,
                oe.esg_emissions_value AS esg_emissions_value,
                oe.esg_uncertainty_absolute_value AS esg_uncertainty_absolute_value,
                (oe.esg_emissions_value / 1000.0) AS esg_emissions_value_t,
                oe.esg_uncertainty_value AS esg_uncertainty_value,
                NULL::integer AS partner_id,
                NULL::integer AS product_id,
                NULL::integer AS product_category_id,
                f.source_id AS source_id,
                s.scope::varchar AS scope,
                oe.uom_id AS uom_id,
                oe.currency_id AS currency_id,
                oe.compute_method::varchar AS compute_method,
                0.0::double precision AS price_subtotal,
                f.database_id AS database_id,
                oe.company_id AS company_id,
                NULL::integer AS account_id,
                oe.esg_emission_multiplicator AS esg_emission_multiplicator
            FROM esg_other_emission oe
            LEFT JOIN esg_emission_factor f ON f.id = oe.esg_emission_factor_id
            LEFT JOIN esg_emission_source s ON s.id = f.source_id
            UNION ALL
            SELECT
                (-aml.id)::integer AS id,
                aml.date AS date,
                aml.date AS date_end,
                (aml.esg_emission_factor_id) AS esg_emission_factor_id,
                aml.move_id AS move_id,
                aml.name::text AS name,
                NULL::text AS note,
                ABS(aml.quantity)::double precision AS quantity,
                aml.esg_emissions_value AS esg_emissions_value,
                aml.esg_uncertainty_absolute_value AS esg_uncertainty_absolute_value,
                COALESCE(aml.esg_emissions_value, 0.0) / 1000.0 AS esg_emissions_value_t,
                aml.esg_uncertainty_value AS esg_uncertainty_value,
                aml.partner_id AS partner_id,
                aml.product_id AS product_id,
                pc.id AS product_category_id,
                f.source_id AS source_id,
                s.scope::varchar AS scope,
                f.uom_id AS uom_id,
                f.currency_id AS currency_id,
                f.compute_method::varchar AS compute_method,
                aml.price_subtotal AS price_subtotal,
                f.database_id AS database_id,
                aml.company_id AS company_id,
                aml.account_id AS account_id,
                aml.esg_emission_multiplicator AS esg_emission_multiplicator
            FROM account_move_line aml
            JOIN account_account aa ON aa.id = aml.account_id
            LEFT JOIN product_product pp ON pp.id = aml.product_id
            LEFT JOIN product_template pt ON pt.id = pp.product_tmpl_id
            LEFT JOIN product_category pc ON pc.id = pt.categ_id
            LEFT JOIN esg_emission_factor f ON f.id = aml.esg_emission_factor_id
            LEFT JOIN esg_emission_source s ON s.id = f.source_id
            WHERE aml.parent_state = 'posted'
              AND aa.account_type IN (
                  'expense', 'expense_other', 'expense_direct_cost', 'asset_fixed'
              )
              AND COALESCE(aml.display_type, '') NOT IN (
                  'line_section', 'line_subsection', 'line_note'
              )
              AND (
                  aml.quantity <> 0
                  OR aml.price_subtotal <> 0
                  OR aml.esg_emission_factor_id IS NOT NULL
              )
            """
        )

    @api.depends("esg_emission_factor_id", "esg_emission_factor_id.activity_type_ids")
    def _compute_activity_type_ids(self,):
        for row in self:
            row.activity_type_ids = row.esg_emission_factor_id.activity_type_ids

    @api.model
    def _prepare_other_emission_vals(self, vals):
        vals = dict(vals or {})
        factor_id = vals.get("esg_emission_factor_id")
        if isinstance(factor_id, (list, tuple)):
            factor_id = factor_id[0] if factor_id else False
        factor = (
            self.env["esg.emission.factor"].browse(int(factor_id)).exists()
            if factor_id
            else self.env["esg.emission.factor"]
        )
        payload = {}
        for key in (
            "name",
            "company_id",
            "date",
            "date_end",
            "esg_emission_factor_id",
            "note",
            "quantity",
            "uom_id",
            "currency_id",
        ):
            if key in vals and vals[key] is not None:
                payload[key] = vals[key]
        if factor_id:
            payload["esg_emission_factor_id"] = factor.id
        if "quantity" in payload:
            payload["quantity"] = int(payload["quantity"])
        if not payload.get("name"):
            payload["name"] = factor.name or self.env._("Other Emission")
        if not payload.get("company_id"):
            payload["company_id"] = self.env.company.id
        if not payload.get("date"):
            payload["date"] = fields.Date.context_today(self)
        return payload

    @api.model
    def search(self, domain, offset=0, limit=None, order=None):
        self.env.flush_all()
        return super().search(domain, offset=offset, limit=limit, order=order)

    def exists(self):
        self.env.flush_all()
        return super().exists()

    def read(self, fields=None, load="_classic_read"):
        self.env.flush_all()
        return super().read(fields=fields, load=load)

    def _fetch_query(self, query, fields):
        self.env.flush_all()
        return super()._fetch_query(query, fields)

    @api.model_create_multi
    def create(self, vals_list):
        Other = self.env["esg.other.emission"]
        created = Other.browse()
        for vals in vals_list:
            created |= Other.create(self._prepare_other_emission_vals(vals))
        self.env.flush_all()
        self.env["esg.carbon.emission.report"].invalidate_model(flush=False)
        return self.browse(created.ids)

    def write(self, vals):
        vals = dict(vals or {})
        positive = self.filtered(lambda row: row.id > 0)
        negative = self.filtered(lambda row: row.id < 0)
        if positive:
            allowed = {
                "name",
                "company_id",
                "date",
                "date_end",
                "esg_emission_factor_id",
                "note",
                "quantity",
                "uom_id",
                "currency_id",
            }
            payload = {key: value for key, value in vals.items() if key in allowed}
            if "quantity" in payload:
                payload["quantity"] = int(payload["quantity"])
            if payload:
                self.env["esg.other.emission"].browse(positive.ids).write(payload)
        if negative:
            payload = {
                key: value
                for key, value in vals.items()
                if key in ("esg_emission_factor_id",)
            }
            if payload:
                lines = self.env["account.move.line"].browse([-row.id for row in negative])
                lines.sudo().write(payload)
        self.env.flush_all()
        self.env["esg.carbon.emission.report"].invalidate_model(flush=False)
        return True

    def unlink(self):
        if any(row.id < 0 for row in self):
            raise UserError(
                self.env._(
                    "Accounting-derived carbon emissions cannot be deleted from the register. "
                    "Edit the underlying journal item instead."
                )
            )
        return self.env["esg.other.emission"].browse(self.ids).unlink()

    def copy(self, default=None):
        if any(row.id < 0 for row in self):
            raise UserError(
                self.env._(
                    "Accounting-derived carbon emissions cannot be duplicated from the register."
                )
            )
        new_ids = []
        for row in self:
            new_other = self.env["esg.other.emission"].browse(row.id).copy(default or {})
            new_ids.append(new_other.id)
        return self.browse(new_ids)

    def action_create_other_emission(self,):
        view = self.env.ref("esg.other_emission_form_view", raise_if_not_found=False)
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("New Other Emission"),
            "res_model": "esg.other.emission",
            "view_mode": "form",
            "views": [(view.id if view else False, "form")],
            "target": "new",
            "context": {
                "default_company_id": self.env.company.id,
                "default_date": fields.Date.context_today(self).isoformat(),
            },
        }

    def action_generate_assignation_rules(self,):
        Rule = self.env["esg.assignation.line"]
        for row in self:
            if row.id >= 0 or not row.esg_emission_factor_id:
                continue
            line = self.env["account.move.line"].browse(-row.id).exists()
            if not line:
                continue
            keys = Rule._line_key_values(line)
            if any(keys.values()):
                Rule._ensure_rule_for_keys(keys, row.esg_emission_factor_id)
        return True
