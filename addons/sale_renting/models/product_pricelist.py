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


def _without_window_keys(mapping: dict) -> dict:
    return {k: v for k, v in mapping.items() if k not in ("start_date", "end_date")}


class RentingProductPricelist(models.Model):
    _inherit = "product.pricelist"

    def _extract_rental_window(self, opts: dict) -> tuple[datetime | None, datetime | None]:
        ctx = self.env.context
        return (
            coerce_datetime(opts.get("start_date", ctx.get("start_date"))),
            coerce_datetime(opts.get("end_date", ctx.get("end_date"))),
        )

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
        if self:
            self.ensure_one()
        if not products:
            return {}
        clean_opts = _without_window_keys(kwargs)
        begin_dt, finish_dt = self._extract_rental_window(kwargs)
        if depth != 0 or not (begin_dt and finish_dt):
            return super()._compute_price_rule(
                products,
                quantity,
                uom=uom,
                date=date,
                depth=depth,
                currency=currency,
                compute_price=compute_price,
                **clean_opts,
            )
        target_ccy = currency or self.currency_id or self.env.company.currency_id
        target_ccy.ensure_one()
        rentables = products.filtered("rent_periodicity")
        standards = products - rentables
        prices = (
            super()._compute_price_rule(
                standards,
                quantity,
                uom=uom,
                date=date,
                depth=depth,
                currency=target_ccy,
                compute_price=compute_price,
                **clean_opts,
            )
            if standards
            else {}
        )
        grouped_ids = defaultdict(list)
        for prod in rentables:
            grouped_ids[normalize_unit_key(prod.rent_periodicity)].append(prod.id)
        anchor_date = date or begin_dt or fields.Datetime.now()
        for unit_key, member_ids in grouped_ids.items():
            subset = products.browse(member_ids).with_prefetch(products._prefetch_ids)
            prices.update(
                self._compute_rental_price_rule(
                    subset,
                    quantity,
                    uom=uom,
                    date=anchor_date,
                    unit_key=unit_key,
                    end_date=finish_dt,
                    start_date=begin_dt,
                    currency=target_ccy,
                    compute_price=compute_price,
                    **clean_opts,
                )
            )
        return prices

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
            return {prod.id: (0.0, False) for prod in products}
        total_units = count_billing_periods(unit_key, start_date, end_date)
        effective_qty = (quantity or 0.0) * total_units
        pool = self._get_applicable_rules(
            products,
            effective_qty,
            uom=uom,
            date=date,
            end_date=end_date,
            start_date=start_date,
            **kwargs,
        )
        slices = self._search_stable_intervals_of_applicable_rules(pool, start_date, end_date)
        totals = dict.fromkeys(products.ids, 0.0)
        pointer = start_date
        stride = timedelta(seconds=PERIOD_SECONDS[unit_key])
        for _lo, hi, rule_slice in slices:
            if hi <= pointer:
                continue
            chunk_count = count_billing_periods(unit_key, pointer, hi)
            if chunk_count <= 0:
                continue
            chunk_limit = pointer + stride * chunk_count
            resolved = self._resolve_applicable_rule_and_price(
                rule_slice,
                products,
                effective_qty,
                pointer,
                uom=uom,
                depth=0,
                currency=currency,
                end_date=chunk_limit,
                start_date=pointer,
                compute_price=True,
                **kwargs,
            )
            for pid, (subtotal, _rid) in resolved.items():
                totals[pid] += subtotal
            pointer = chunk_limit
            if pointer >= end_date:
                break
        return {pid: (amount, False) for pid, amount in totals.items()}

    def _search_stable_intervals_of_applicable_rules(
        self, rules, start_date: datetime, end_date: datetime
    ) -> list[tuple]:
        """Partition ``[start_date, end_date]`` at each rule start/end boundary inside it."""
        marks = {start_date, end_date}
        for rule in rules:
            for edge in (rule.date_start, rule.date_end):
                if edge and start_date < edge < end_date:
                    marks.add(edge)
        timeline = sorted(marks)
        return [
            (
                lo,
                hi,
                rules.filtered(
                    lambda r, a=lo, b=hi: (not r.date_start or r.date_start <= a)
                    and (not r.date_end or r.date_end >= b)
                ),
            )
            for lo, hi in zip(timeline, timeline[1:], strict=False)
        ]

    def _get_applicable_rules_domain(
        self, products, *, date=None, quantity=None, uom=None, **kwargs
    ):
        begin_dt = coerce_datetime(kwargs.get("start_date"))
        finish_dt = coerce_datetime(kwargs.get("end_date"))
        if not (begin_dt and finish_dt):
            return super()._get_applicable_rules_domain(
                products, uom=uom, date=date, quantity=quantity, **kwargs
            )
        base_dom = super()._get_applicable_rules_domain(
            products, uom=uom, date=None, quantity=quantity, **kwargs
        )
        window_match = (Domain("date_start", "=", False) | Domain("date_start", "<", finish_dt)) & (
            Domain("date_end", "=", False) | Domain("date_end", ">", begin_dt)
        )
        return base_dom & window_match
