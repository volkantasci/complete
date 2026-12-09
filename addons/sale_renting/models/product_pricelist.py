# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from odoo import fields, models
from odoo.fields import Domain

from .periodicity import (
    PERIOD_SECONDS,
    coerce_datetime,
    count_billing_periods,
    normalize_unit_key,
)


class RentingProductPricelist(models.Model):
    _inherit = "product.pricelist"

    def _extract_rental_window(self, kwargs: dict) -> tuple[datetime | None, datetime | None]:
        raw_start = kwargs.get("start_date", self.env.context.get("start_date"))
        raw_end = kwargs.get("end_date", self.env.context.get("end_date"))
        return coerce_datetime(raw_start), coerce_datetime(raw_end)

    def _compute_price_rule(
        self,
        products,
        quantity,
        *,
        currency=None,
        uom=None,
        date=False,
        compute_price=True,
        depth=0,
        **kwargs,
    ) -> dict:
        self and self.ensure_one()
        if not products:
            return {}
        start_dt, end_dt = self._extract_rental_window(kwargs)
        if depth != 0 or not start_dt or not end_dt:
            stripped = {
                key: val for key, val in kwargs.items() if key not in ("start_date", "end_date")
            }
            return super()._compute_price_rule(
                products,
                quantity,
                currency=currency,
                uom=uom,
                date=date,
                compute_price=compute_price,
                depth=depth,
                **stripped,
            )

        resolved_currency = currency or self.currency_id or self.env.company.currency_id
        resolved_currency.ensure_one()
        rental_items = products.filtered(lambda item: bool(item.rent_periodicity))
        regular_items = products - rental_items
        output = {}
        if regular_items:
            plain_kwargs = {
                key: val for key, val in kwargs.items() if key not in ("start_date", "end_date")
            }
            output.update(
                super()._compute_price_rule(
                    regular_items,
                    quantity,
                    currency=resolved_currency,
                    uom=uom,
                    date=date,
                    compute_price=compute_price,
                    depth=depth,
                    **plain_kwargs,
                )
            )

        buckets = defaultdict(list)
        for item in rental_items:
            buckets[normalize_unit_key(item.rent_periodicity)].append(item.id)

        ref_date = date or start_dt or fields.Datetime.now()
        base_kwargs = {
            key: val for key, val in kwargs.items() if key not in ("start_date", "end_date")
        }
        for unit_key, id_list in buckets.items():
            group_records = products.browse(id_list).with_prefetch(products._prefetch_ids)
            output.update(
                self._compute_rental_price_rule(
                    group_records,
                    quantity,
                    unit_key=unit_key,
                    start_date=start_dt,
                    end_date=end_dt,
                    date=ref_date,
                    currency=resolved_currency,
                    uom=uom,
                    compute_price=compute_price,
                    **base_kwargs,
                )
            )
        return output

    def _compute_rental_price_rule(
        self,
        products,
        quantity: float,
        *,
        unit_key: str,
        start_date: datetime,
        end_date: datetime,
        date: datetime,
        currency,
        uom=None,
        compute_price: bool = True,
        **kwargs,
    ) -> dict:
        if not compute_price or start_date >= end_date:
            return {item.id: (0.0, False) for item in products}

        total_periods = count_billing_periods(unit_key, start_date, end_date)
        scaled_qty = (quantity or 0.0) * total_periods
        candidates = self._get_applicable_rules(
            products,
            scaled_qty,
            date=date,
            uom=uom,
            start_date=start_date,
            end_date=end_date,
            **kwargs,
        )
        segments = self._search_stable_intervals_of_applicable_rules(
            candidates, start_date, end_date
        )
        accumulated = {item.id: 0.0 for item in products}
        cursor = start_date
        unit_delta = timedelta(seconds=PERIOD_SECONDS[unit_key])
        for _seg_start, seg_end, active_rules in segments:
            if seg_end <= cursor:
                continue
            step_periods = count_billing_periods(unit_key, cursor, seg_end)
            if step_periods <= 0:
                continue
            step_end = cursor + unit_delta * step_periods
            partial = self._resolve_applicable_rule_and_price(
                active_rules,
                products,
                scaled_qty,
                cursor,
                currency=currency,
                uom=uom,
                compute_price=True,
                depth=0,
                start_date=cursor,
                end_date=step_end,
                **kwargs,
            )
            for prod_id, (amount, _rule_id) in partial.items():
                accumulated[prod_id] += amount
            cursor = step_end
            if cursor >= end_date:
                break
        return {prod_id: (total, False) for prod_id, total in accumulated.items()}

    def _search_stable_intervals_of_applicable_rules(
        self,
        rules,
        start_date: datetime,
        end_date: datetime,
    ) -> list[tuple]:
        """Split ``[start_date, end_date]`` wherever any rule validity window begins or ends."""
        pivots = {start_date, end_date}
        for rule in rules:
            if rule.date_start and start_date < rule.date_start < end_date:
                pivots.add(rule.date_start)
            if rule.date_end and start_date < rule.date_end < end_date:
                pivots.add(rule.date_end)
        ordered = sorted(pivots)
        intervals = []
        for left, right in zip(ordered, ordered[1:], strict=False):
            covering = rules.filtered(
                lambda r, lo=left, hi=right: (not r.date_start or r.date_start <= lo)
                and (not r.date_end or r.date_end >= hi)
            )
            intervals.append((left, right, covering))
        return intervals

    def _get_applicable_rules_domain(
        self, products, *, date=None, quantity=None, uom=None, **kwargs
    ):
        start_dt = coerce_datetime(kwargs.get("start_date"))
        end_dt = coerce_datetime(kwargs.get("end_date"))
        if not start_dt or not end_dt:
            return super()._get_applicable_rules_domain(
                products, date=date, quantity=quantity, uom=uom, **kwargs
            )
        domain = super()._get_applicable_rules_domain(
            products, date=None, quantity=quantity, uom=uom, **kwargs
        )
        overlap = Domain.AND(
            [
                Domain("date_start", "=", False) | Domain("date_start", "<", end_dt),
                Domain("date_end", "=", False) | Domain("date_end", ">", start_dt),
            ]
        )
        return domain & overlap
