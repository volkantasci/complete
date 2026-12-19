# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class CommissionPlan(
    models.Model):
    _name = "commission.plan"
    _description = "Commission Plan"
    _order = "name"

    name = fields.Char(string="Name", required=True)
    active = fields.Boolean(default=True)
    product_id = fields.Many2one(
        comodel_name="product.product",
        string="Purchase Default Product",
        domain=[("purchase_ok", "=", True)],
        default=lambda self: self.env.ref(
            "partner_commission.product_commission", raise_if_not_found=False
        ),
        required=True,
    )
    commission_rule_ids = fields.One2many(
        comodel_name="commission.rule",
        inverse_name="plan_id",
        string="Rules",
        copy=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
    )

    def _match_rules(self, product, template=False, pricelist=False):
        """Return the winning rule for a product in this plan.

        Categories are visited from the deepest category of the product up to the
        root. The first category with a matching rule (ordered by sequence) wins.
        """
        self.ensure_one()
        Product = self.env["product.product"]
        if isinstance(product, int):
            product = Product.browse(product)
        elif product and product._name != "product.product":
            product = Product.browse(product.id)
        if not product:
            return self.env["commission.rule"]

        category_path = product.categ_id.parent_path or str(product.categ_id.id)
        category_ids = [int(part) for part in category_path.split("/") if part]
        template_id = template.id if template else False
        pricelist_id = pricelist.id if pricelist else False
        Rule = self.env["commission.rule"]
        for category_id in reversed(category_ids):
            domain = [
                ("plan_id", "=", self.id),
                ("category_id", "=", category_id),
                "|",
                ("product_id", "=", False),
                ("product_id", "=", product.id),
            ]
            if template_id:
                domain += ["|", ("template_id", "=", False), ("template_id", "=", template_id)]
            else:
                domain += [("template_id", "=", False)]
            if pricelist_id:
                domain += ["|", ("pricelist_id", "=", False), ("pricelist_id", "=", pricelist_id)]
            else:
                domain += [("pricelist_id", "=", False)]
            rule = Rule.search(domain, order="sequence asc, id asc", limit=1)
            if rule:
                return rule
        return self.env["commission.rule"]


class CommissionRule(
    models.Model):
    _name = "commission.rule"
    _description = "Commission Rule"
    _order = "sequence, id"

    plan_id = fields.Many2one(
        comodel_name="commission.plan",
        string="Commission Plan",
        required=True,
        ondelete="cascade",
        index=True,
    )
    category_id = fields.Many2one(
        comodel_name="product.category",
        string="Product Category",
        required=True,
        ondelete="cascade",
    )
    product_id = fields.Many2one(
        comodel_name="product.product",
        string="Product",
        ondelete="cascade",
    )
    template_id = fields.Many2one(
        comodel_name="sale.order.template",
        string="Sale Order Template",
        ondelete="cascade",
        domain=[("template_type", "=", "quotation")],
    )
    pricelist_id = fields.Many2one(
        comodel_name="product.pricelist",
        string="Pricelist",
        ondelete="cascade",
    )
    rate = fields.Float(string="Rate", required=True, default=0.0)
    is_capped = fields.Boolean(string="Capped", required=True, default=False)
    max_commission = fields.Float(string="Max Commission", default=0.0)
    sequence = fields.Integer(string="Sequence", default=10)

    _check_rate = models.Constraint("CHECK (rate >= 0 AND rate <= 100)",
        "A commission rate must stay within the 0 to 100 range.",
    )
    _check_combination_unique_index = models.UniqueIndex((
        "(plan_id, COALESCE(category_id, -1), COALESCE(product_id, -1), "
        "COALESCE(template_id, -1), COALESCE(pricelist_id, -1))"),
        "Each plan accepts only one rule for a given category, product, template, "
        "and pricelist combination.",
    )

    @api.constrains("product_id", "category_id")
    def _check_product_category(self) -> None:
        for commission_rule in self:
            if (
                commission_rule.product_id
                and commission_rule.product_id.categ_id != commission_rule.category_id
            ):
                raise ValidationError(
                    _("The selected product belongs to a different product category than the rule.")
                )

    @api.onchange("is_capped")
    def _onchange_is_capped(self) -> None:
        if not self.is_capped:
            self.max_commission = 0.0
