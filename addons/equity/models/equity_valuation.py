# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from dateutil.relativedelta import relativedelta
from odoo import api, fields, models


def safe_division(numerator, denominator) -> float:
    if not denominator:
        return 0.0
    return (numerator or 0.0) / denominator


class EquityValuation(models.Model,):
    _name = "equity.valuation"
    _description = "Equity Valuation"
    _inherit = ["mail.thread"]
    _check_company_auto = True
    _order = "date desc, id desc"

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        related="partner_id.company_id",
        store=True,
        readonly=True,
    )
    event = fields.Selection(
        selection=[
            ("audit", "Audit"),
            ("transaction", "Transaction"),
        ],
        string="Event",
        default="transaction",
        required=True,
    )
    date = fields.Date(
        string="Date",
        default=fields.Date.context_today,
        required=True,
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Company",
        domain="[('is_company', '=', True)]",
        default=lambda self: self.env.company.partner_id.id,
        required=True,
        index=True,
        check_company=True,
    )
    equity_currency_id = fields.Many2one(
        "res.currency",
        string="Equity Currency",
        related="partner_id.equity_currency_id",
        readonly=True,
    )
    securities = fields.Float(
        string="Total Securities",
        compute="_compute_securities_and_shares",
        readonly=True,
    )
    shares = fields.Float(
        string="Total Shares",
        compute="_compute_securities_and_shares",
        readonly=True,
    )
    security_price = fields.Monetary(
        string="Price per Security",
        currency_field="equity_currency_id",
        compute="_compute_security_price",
        readonly=True,
    )
    share_price = fields.Float(
        string="Price per Share",
        digits=0,
        compute="_compute_share_price",
        inverse="_inverse_share_price",
    )
    valuation = fields.Monetary(
        string="Valuation",
        currency_field="equity_currency_id",
        default=0.0,
    )
    attachment_ids = fields.One2many(
        "ir.attachment",
        "res_id",
        string="Attachments",
        domain=[("res_model", "=", "equity.valuation")],
    )
    attachment_number = fields.Integer(
        string="Number of Attachments",
        compute="_compute_attachment_number",
    )

    @api.depends("partner_id", "date")
    def _compute_securities_and_shares(self):
        CapTable = self.env["equity.cap.table"].sudo()
        for valuation in self:
            if not valuation.partner_id or not valuation.date:
                valuation.securities = 0.0
                valuation.shares = 0.0
                continue
            self.env["equity.cap.table"].invalidate_model()
            rows = CapTable.with_context(current_date=valuation.date).search(
                [("partner_id", "=", valuation.partner_id.id)]
            )
            valuation.securities = sum(rows.mapped("securities"))
            valuation.shares = sum(
                row.securities for row in rows if row.securities_type == "shares"
            )

    @api.depends("valuation", "securities")
    def _compute_security_price(self) -> None:
        for valuation in self:
            price = safe_division(valuation.valuation, valuation.securities)
            valuation.security_price = price

    @api.depends("valuation", "shares")
    def _compute_share_price(self) -> None:
        for valuation in self:
            unit_price = safe_division(valuation.valuation, valuation.shares)
            valuation.share_price = unit_price

    def _inverse_share_price(self):
        for valuation in self:
            valuation.valuation = (valuation.share_price or 0.0) * (valuation.shares or 0.0)

    @api.depends("attachment_ids")
    def _compute_attachment_number(self):
        for valuation in self:
            valuation.attachment_number = len(valuation.attachment_ids)

    def _chart_dates(self, freq="month", limit=12):
        today = fields.Date.context_today(self)
        limit = max(int(limit or 12), 1)
        if freq == "year":
            return [today - relativedelta(years=limit - 1 - index) for index in range(limit)]
        if freq == "week":
            return [today - relativedelta(weeks=limit - 1 - index) for index in range(limit)]
        if freq == "day":
            return [today - relativedelta(days=limit - 1 - index) for index in range(limit)]
        return [today - relativedelta(months=limit - 1 - index) for index in range(limit)]

    def get_valuation_chart_data(self, data_function, freq="month", limit=12):
        record = self[:1] if self else self.env["equity.valuation"]
        partner = record.partner_id if record else self.env["res.partner"]
        if not partner and self.env.context.get("partner_id"):
            partner = self.env["res.partner"].browse(self.env.context["partner_id"])
        if not partner:
            partner = self.env.company.partner_id
        Valuation = self.env["equity.valuation"]
        points = []
        for point_date in self._chart_dates(freq=freq, limit=limit):
            value = None
            if data_function:
                if callable(data_function):
                    for args in ((partner, point_date), (point_date,), (record, point_date)):
                        try:
                            value = data_function(*args)
                            break
                        except TypeError:
                            continue
                elif isinstance(data_function, str):
                    target = partner if hasattr(partner, data_function) else record
                    method = getattr(target, data_function, None) if target else None
                    if method:
                        try:
                            value = method(point_date)
                        except TypeError:
                            value = method()
            if value is None:
                latest = Valuation.search(
                    [("partner_id", "=", partner.id), ("date", "<=", point_date)],
                    order="date DESC, id DESC",
                    limit=1,
                )
                value = latest.valuation if latest else 0.0
            points.append({"x": point_date.isoformat(), "y": value})
        return points

    @api.model
    def get_all_partners_valuation_chart_data(self) -> list:
        partners = self.search([]).mapped("partner_id")
        result = []
        for partner in partners:
            values = (
                self.env["equity.valuation"]
                .with_context(partner_id=partner.id)
                .get_valuation_chart_data(None, freq="month", limit=12)
            )
            latest = self.search(
                [("partner_id", "=", partner.id)],
                order="date DESC, id DESC",
                limit=1,
            )
            currency = (
                partner.equity_currency_id
                or partner.company_id.currency_id
                or self.env.company.currency_id
            )
            result.append(
                {
                    "partner_id": partner.id,
                    "name": partner.name,
                    "currency": {
                        "id": currency.id,
                        "symbol": currency.symbol,
                        "position": currency.position,
                        "decimal_places": currency.decimal_places,
                    },
                    "values": values,
                    "last_valuation": latest.valuation if latest else 0.0,
                }
            )
        result.sort(key=lambda item: item["partner_id"])
        return result
