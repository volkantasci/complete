# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import math

from odoo import api, models
from odoo.exceptions import UserError
from odoo.http import request
from odoo.tools.misc import format_amount

CYCLES_PER_YEAR = {
    "day": 365.0,
    "week": 52.0,
    "month": 12.0,
    "year": 1.0,
}

LOWER_SINGULAR_UNIT = {
    "day": "day",
    "week": "week",
    "month": "month",
    "year": "year",
}

DONATION_XMLID = "website_sale_subscription.product_recurring_donation"
DONATION_SEED_PLANS = (
    ("product_recurring_donation_pricing_monthly", "sale_subscription.plan_monthly"),
    ("product_recurring_donation_pricing_yearly", "sale_subscription.plan_yearly"),
)


def _current_cart_record(env):
    if request and getattr(request, "cart", None) is not None:
        return request.cart
    return env["sale.order"]


def _coerce_plan_id(raw_value) -> int:
    if not raw_value:
        return 0
    if hasattr(raw_value, "id"):
        return raw_value.id or 0
    try:
        return int(raw_value)
    except (TypeError, ValueError):
        return 0


def _validate_shared_optional_plans(templates) -> None:
    for tmpl in templates.filtered("recurring_invoice"):
        recurring_optionals = tmpl.optional_product_ids.filtered("recurring_invoice")
        if not recurring_optionals:
            continue
        parent_plans = set(tmpl.sudo().subscription_rule_ids.mapped("plan_id").ids)
        for optional in recurring_optionals:
            opt_plans = set(optional.sudo().subscription_rule_ids.mapped("plan_id").ids)
            if not (parent_plans & opt_plans):
                raise UserError(
                    templates.env._(
                        "Optional recurring product '%(opt)s' must share at least one "
                        "billing plan with '%(main)s'.",
                        opt=optional.display_name,
                        main=tmpl.display_name,
                    )
                )


class ProductTemplateWebsiteSubscription(models.Model):
    _inherit = "product.template"

    @api.model
    def _ensure_recurring_donation_pricings(self):
        """Create the recurring donation pricelist rules on the seeded template (R46).

        Idempotent: skips rules whose data key already exists and skips plans
        bound to a company, because the donation product is shared between
        companies. The helper returns the template so callers can chain it.
        """
        donation_tmpl = self.env.ref(DONATION_XMLID, raise_if_not_found=False)
        if not donation_tmpl:
            return self.env["product.template"]
        IrModelData = self.env["ir.model.data"].sudo()
        Item = self.env["product.pricelist.item"].sudo()
        for item_name, plan_xmlid in DONATION_SEED_PLANS:
            full_xmlid = f"website_sale_subscription.{item_name}"
            if self.env.ref(full_xmlid, raise_if_not_found=False):
                continue
            plan = self.env.ref(plan_xmlid, raise_if_not_found=False)
            if not plan or plan.company_id:
                continue
            created = Item.create(
                {
                    "pricelist_id": False,
                    "applied_on": "1_product",
                    "product_tmpl_id": donation_tmpl.id,
                    "plan_id": plan.id,
                    "compute_price": "fixed",
                    "fixed_price": 1.0,
                }
            )
            IrModelData.create(
                {
                    "module": "website_sale_subscription",
                    "name": item_name,
                    "model": "product.pricelist.item",
                    "res_id": created.id,
                    "noupdate": True,
                }
            )
        return donation_tmpl

    @api.model
    def _create_recurring_donation_rules(self):
        """Deprecated alias kept for the product-template helper name (R46)."""
        return self._ensure_recurring_donation_pricings()

    @api.constrains("optional_product_ids", "recurring_invoice")
    def _constraints_optional_product_ids(self) -> None:
        _validate_shared_optional_plans(self)

    def _is_donation(self):
        self.ensure_one()
        donation_ref = self.env.ref(DONATION_XMLID, raise_if_not_found=False)
        if donation_ref and self.id == donation_ref.id:
            return True
        return super()._is_donation()

    def _is_purchasable(self, product: "models.Model | None" = None) -> bool:
        allowed = super()._is_purchasable(product=product)
        if not allowed or not self.recurring_invoice:
            return allowed
        cart = _current_cart_record(self.env)
        has_one_time = cart._has_one_time_sale() if cart else False
        if has_one_time and not self.allow_one_time_sale:
            return False
        locked_plan = cart.plan_id if cart else self.env["sale.subscription.plan"]
        if self.allow_one_time_sale and not locked_plan:
            return True
        pricelist = (
            request.pricelist
            if request and getattr(request, "pricelist", None) is not None
            else (cart.pricelist_id if cart else self.env["product.pricelist"])
        )
        variant = product or self.product_variant_id
        rule = self._get_recurring_pricing(
            pricelist=pricelist,
            variant=variant if variant and variant._name == "product.product" else None,
            plan_id=locked_plan or None,
        )
        return bool(rule)

    def _get_recurring_pricing(
        self, pricelist=None, variant=None, plan_id=None, quantity=1.0, date=None
    ):
        resolved_plan = plan_id if plan_id is not None else self.env.context.get("plan_id")
        parent_lookup = super()._get_recurring_pricing
        return parent_lookup(
            pricelist=pricelist,
            variant=variant,
            plan_id=resolved_plan,
            quantity=quantity,
            date=date,
        )

    def _build_plan_rows(
        self,
        rules,
        product_or_template,
        quantity,
        uom,
        website,
        currency,
        product_taxes,
        mapped_taxes,
        original_list_price,
        locked_plan,
    ):
        staged = []
        for rule in rules:
            plan = rule.plan_id
            raw_amount = rule._compute_subscription_price(
                product_or_template, quantity, uom, currency
            )
            taxed_price = self._apply_taxes_to_price(
                raw_amount,
                currency,
                product_taxes=product_taxes,
                taxes=mapped_taxes,
                website=website,
            )
            orig_plan_price = False
            if rule.is_plain_discount:
                raw_orig = rule._compute_price_before_discount(
                    product=product_or_template,
                    quantity=quantity or 1.0,
                    uom=uom,
                    currency=currency,
                )
                orig_plan_price = self._apply_taxes_to_price(
                    raw_orig,
                    currency,
                    product_taxes=product_taxes,
                    taxes=mapped_taxes,
                    website=website,
                )
            unit_code = plan.billing_period_unit or "month"
            period_value = max(plan.billing_period_value or 1, 1)
            per_year = CYCLES_PER_YEAR.get(unit_code, 12.0)
            staged.append(
                {
                    "rule": rule,
                    "plan": plan,
                    "price": taxed_price,
                    "original_plan_price": orig_plan_price,
                    "unit_code": unit_code,
                    "period_value": period_value,
                    "per_year": per_year,
                    "cycle_years": period_value / per_year,
                }
            )
        if not staged:
            return []
        shortest = min(staged, key=lambda item: item["cycle_years"])
        min_per_year = shortest["per_year"]
        min_unit_label = LOWER_SINGULAR_UNIT.get(shortest["unit_code"], "month")
        baseline_rate = shortest["price"] / float(shortest["period_value"])
        max_price = max(item["price"] for item in staged)
        is_service = self.type == "service"
        rows = []
        for item in staged:
            rule = item["rule"]
            plan = item["plan"]
            normalized = (item["price"] / float(item["period_value"])) * (
                item["per_year"] / float(min_per_year)
            )
            if rule.is_plain_discount:
                discount_pct = math.floor(rule.price_discount or 0.0)
            elif self.allow_one_time_sale:
                ref_amt = original_list_price
                discount_pct = (
                    math.floor(((ref_amt - item["price"]) * 100.0) / ref_amt) if ref_amt > 0 else 0
                )
            elif not is_service:
                discount_pct = (
                    math.floor(((max_price - item["price"]) * 100.0) / max_price)
                    if max_price > 0
                    else 0
                )
            else:
                discount_pct = (
                    math.floor(((baseline_rate - normalized) * 100.0) / baseline_rate)
                    if baseline_rate > 0
                    else 0
                )
            orig_amt = item["original_plan_price"]
            show_orig = bool(orig_amt and currency.compare_amounts(orig_amt, item["price"]) == 1)
            rounded_norm = currency.round(normalized)
            min_rate_str = format_amount(self.env, rounded_norm, currency)
            rows.append(
                {
                    "plan_id": plan.id,
                    "pricing_id": rule.id,
                    "name": plan.name,
                    "table_name": plan.name if is_service else plan.delivery_period_display,
                    "billing_period_display_sentence": plan.billing_period_display_sentence,
                    "price": item["price"],
                    "formatted_price": format_amount(self.env, item["price"], currency),
                    "original_plan_price": orig_amt if show_orig else False,
                    "formatted_original_price": (
                        format_amount(self.env, orig_amt, currency) if show_orig else ""
                    ),
                    "to_minimum_billing_period": rounded_norm,
                    "minimum_billing_unit": min_unit_label,
                    "formatted_minimum_rate": f"{min_rate_str} / {min_unit_label}",
                    "discounted_price": discount_pct if discount_pct >= 1 else 0,
                    "can_be_added": (not locked_plan) or plan.id == locked_plan.id,
                }
            )
        return rows

    def _get_additional_combination_info(
        self, product_or_template, quantity, uom, website, pricelist, fiscal_position, **kwargs
    ):
        info = super()._get_additional_combination_info(
            product_or_template, quantity, uom, website, pricelist, fiscal_position, **kwargs
        )
        if bool(self.recurring_invoice) is False:
            return info
        currency = website.currency_id.with_context(self.env.context)
        original_list_price = info["price"]
        cart = _current_cart_record(self.env)
        locked_plan = cart.plan_id if cart else self.env["sale.subscription.plan"]
        has_one_time = cart._has_one_time_sale() if cart else False
        allow_one_time = bool(self.allow_one_time_sale and not locked_plan)
        variant = product_or_template if product_or_template._name == "product.product" else None
        rules = (
            self.env["product.pricelist.item"]
            if (has_one_time and not self.allow_one_time_sale)
            else self._get_recurring_pricings(
                pricelist=pricelist,
                variant=variant,
                plan_id=locked_plan or None,
                quantity=quantity or 1.0,
            )
        )
        product_taxes = product_or_template.sudo().taxes_id._filter_taxes_by_company()
        mapped_taxes = fiscal_position.map_tax(product_taxes) if fiscal_position else product_taxes
        pricings = self._build_plan_rows(
            rules,
            product_or_template,
            quantity or 1.0,
            uom,
            website,
            currency,
            product_taxes,
            mapped_taxes,
            original_list_price,
            locked_plan,
        )
        requested_plan_id = _coerce_plan_id(self.env.context.get("plan_id"))
        allow_recurring = bool(pricings and not has_one_time)
        selected_row = None
        if allow_recurring:
            target_id = requested_plan_id or (locked_plan.id if locked_plan else 0)
            if target_id:
                selected_row = next((row for row in pricings if row["plan_id"] == target_id), None)
            if selected_row is None and not allow_one_time:
                selected_row = pricings[0]
        is_plan_possible = bool(allow_recurring or allow_one_time)
        if selected_row:
            active_price = selected_row["price"]
            default_plan_id = selected_row["plan_id"]
            default_plan_price = selected_row["price"]
            cycle_text = selected_row["billing_period_display_sentence"]
        else:
            active_price = original_list_price
            default_plan_id = False
            default_plan_price = original_list_price
            cycle_text = ""
        info.update(
            {
                "is_subscription": True,
                "pricings": pricings,
                "is_plan_possible": is_plan_possible,
                "price": active_price,
                "original_list_price": original_list_price,
                "formatted_original_list_price": format_amount(
                    self.env, original_list_price, currency
                ),
                "subscription_default_pricing_price": default_plan_price,
                "subscription_default_pricing_plan_id": default_plan_id,
                "subscription_pricing_select": bool(
                    len(pricings) > 1 or (allow_one_time and pricings)
                ),
                "prevent_sale": bool(info.get("prevent_sale") or not is_plan_possible),
                "allow_one_time_sale": allow_one_time,
                "allow_recurring": allow_recurring,
                "product_type": self.type,
                "temporal_unit_display": cycle_text,
            }
        )
        return info

    def _search_render_results_prices(self, mapping, combination_info):
        if combination_info.get("is_subscription"):
            if not combination_info.get("is_plan_possible") or combination_info.get("hide_price"):
                return ""
            currency = mapping["search_item_metadata"]["display_currency"]
            return self.env["ir.ui.view"]._render_template(
                "website_sale_subscription.subscription_search_result_price",
                {"combination_info": combination_info, "currency": currency},
            )
        fallback_html = super()._search_render_results_prices(mapping, combination_info)
        return fallback_html

    def _get_sales_prices(self, pricelist_sudo, fiscal_position_sudo, website):
        prices = super()._get_sales_prices(pricelist_sudo, fiscal_position_sudo, website)
        currency = website.currency_id
        ctx_plan_id = _coerce_plan_id(self.env.context.get("plan_id")) or None
        for tmpl in self.filtered("recurring_invoice"):
            entry = prices.get(tmpl.id)
            if entry is None:
                continue
            rule = tmpl._get_recurring_pricing(
                pricelist=pricelist_sudo,
                variant=tmpl.product_variant_id,
                plan_id=ctx_plan_id,
            )
            if rule:
                raw_price = rule._compute_subscription_price(
                    tmpl.product_variant_id or tmpl, 1.0, tmpl._get_main_uom(), currency
                )
                product_taxes = tmpl.sudo().taxes_id._filter_taxes_by_company()
                taxes = fiscal_position_sudo.map_tax(product_taxes)
                entry["raw_pricelist_price"] = raw_price
                entry["pricelist_rule_id"] = rule.id
                entry["price_reduce"] = tmpl._apply_taxes_to_price(
                    raw_price, currency, product_taxes=product_taxes, taxes=taxes, website=website
                )
                if rule.is_plain_discount:
                    raw_before = rule._compute_price_before_discount(
                        product=tmpl.product_variant_id or tmpl,
                        quantity=1.0,
                        uom=tmpl._get_main_uom(),
                        currency=currency,
                    )
                    if currency.compare_amounts(raw_before, raw_price) == 1:
                        entry["base_price"] = tmpl._apply_taxes_to_price(
                            raw_before,
                            currency,
                            product_taxes=product_taxes,
                            taxes=taxes,
                            website=website,
                        )
                entry.update(
                    {
                        "is_subscription": True,
                        "is_plan_possible": True,
                        "temporal_unit_display": rule.plan_id.billing_period_display_sentence,
                    }
                )
            else:
                entry.update(
                    {
                        "is_subscription": True,
                        "is_plan_possible": bool(tmpl.allow_one_time_sale and not ctx_plan_id),
                        "temporal_unit_display": "",
                    }
                )
        return prices
