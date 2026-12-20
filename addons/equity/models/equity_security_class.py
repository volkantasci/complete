# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class EquitySecurityClass(models.Model,):
    _name = "equity.security.class"
    _description = "Equity Security Class"
    _order = "sequence, name, id"

    name = fields.Char(required=True)
    sequence = fields.Integer(required=True, default=10)
    class_type = fields.Selection(selection=[
        ("shares", "Shares"),
        ("options", "Options"),
    ], string="Type", default="shares", required=True)
    share_votes = fields.Integer(
        string="Votes per Share",
        compute="_compute_share_votes",
        store=True,
        readonly=False,
        precompute=True,
        required=True,
    )
    dividend_payout = fields.Boolean(
        string="Dividend Payout",
        compute="_compute_dividend_payout",
        store=True,
        readonly=False,
        precompute=True,
    )

    @api.depends("class_type")
    def _compute_share_votes(self) -> None:
        for security_class in self:
            security_class.share_votes = 1 if security_class.class_type == "shares" else 0

    @api.depends("class_type")
    def _compute_dividend_payout(self) -> None:
        for security_class in self:
            security_class.dividend_payout = security_class.class_type == "shares"

    def write(self, vals):
        if "class_type" in vals:
            for security_class in self:
                if security_class.class_type != vals["class_type"]:
                    security_class._check_existing_transactions()
        return super().write(vals)

    def _check_existing_transactions(self) -> None:
        self.ensure_one()
        transaction_count = (
            self.env["equity.transaction"]
            .sudo()
            .search_count(
                [
                    "|",
                    ("security_class_id", "=", self.id),
                    ("destination_class_id", "=", self.id),
                ],
                limit=1,
            )
        )
        if transaction_count:
            raise ValidationError(
                _(
                    "The type of a security class cannot be changed once transactions "
                    "reference it."
                )
            )

    @api.depends("name", "class_type")
    @api.depends_context("formatted_display_name", "holder_id", "partner_id", "current_date")
    def _compute_display_name(self):
        formatted = self.env.context.get("formatted_display_name")
        holder_id = self.env.context.get("holder_id") or self.env.context.get("partner_id")
        if isinstance(formatted, int) and not isinstance(formatted, bool):
            holder_id = formatted
        balances = {}
        if formatted and holder_id:
            for security_class in self:
                if security_class.id:
                    balances[security_class.id] = security_class._get_holder_balance(holder_id)
        for security_class in self:
            label = security_class.name or ""
            if formatted and holder_id and security_class.id in balances:
                balance = balances[security_class.id]
                label = f"{label} ({balance:,.2f})"
            security_class.display_name = label

    def _get_holder_balance(self, holder_id):
        self.ensure_one()
        context = {
            key: value
            for key, value in self.env.context.items()
            if key not in ("formatted_display_name", "holder_id", "partner_id")
        }
        rows = (
            self.env["equity.cap.table"]
            .sudo()
            .with_context(**context)
            .search(
                [
                    ("security_class_id", "=", self.id),
                    ("holder_id", "=", holder_id),
                ]
            )
        )
        return sum(rows.mapped("securities"))

    def _get_securities_per_class(self) -> dict:
        security_classes = self if self else self.search([])
        result = {security_class.id: 0.0 for security_class in security_classes}
        rows = self.env["equity.cap.table"].search(
            [("security_class_id", "in", list(result.keys()))]
        )
        for row in rows:
            if row.security_class_id.id in result:
                result[row.security_class_id.id] += row.securities
        return result

    def _get_cap_table_data(self) -> list:
        self.ensure_one()
        rows = self.env["equity.cap.table"].search(
            [("security_class_id", "=", self.id)]
        )
        return [
            {
                "holder_id": row.holder_id.id or False,
                "holder_name": row.holder_id.name or _("Unassigned"),
                "securities": row.securities,
                "ownership": row.ownership,
                "voting_rights": row.voting_rights,
                "dividend_payout": row.dividend_payout,
                "dilution": row.dilution,
                "valuation": row.valuation,
            }
            for row in rows
        ]
