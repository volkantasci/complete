# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError


class MockAccountMovePreviewWizard(models.TransientModel):
    _name = "mock.account.move.wizard"
    _description = "Preview of Journal Entry"

    reference = fields.Char(string="Reference", required=True)
    date = fields.Date(string="Accounting Date", required=True)
    journal_id = (
        fields.Many2one(
            comodel_name="account.journal",
            string="Journal",
            required=True,
            domain="[('type', '=', 'general')]",
        )
    )
    payslip_ids = (
        fields.Many2many(
            comodel_name="hr.payslip",
            string="Payslips",
        )
    )
    line_ids = (
        fields.One2many(
            comodel_name="mock.account.move.line",
            inverse_name="wizard_id",
            string="Journal Items",
        )
    )
    company_id = (
        fields.Many2one(
            comodel_name="res.company",
            default=lambda self: self.env.company,
        )
    )
    currency_id = (
        fields.Many2one(
            comodel_name="res.currency",
            default=lambda self: self.env.company.currency_id,
        )
    )
    total_debit = (
        fields.Monetary(
            string="Total Debit",
            compute="_compute_totals",
            currency_field="currency_id",
        )
    )
    total_credit = (
        fields.Monetary(
            string="Total Credit",
            compute="_compute_totals",
            currency_field="currency_id",
        )
    )

    def _preview_line_commands(self, move_values):
        """Turn builder line dicts into One2many create commands."""
        commands = []
        for command in move_values["line_ids"]:
            line = command[2]
            commands.append(
                Command.create(
                    {
                        "account_id": line.get("account_id"),
                        "partner_id": line.get("partner_id") or False,
                        "name": line.get("name") or "",
                        "debit": line.get("debit", 0.0),
                        "credit": line.get("credit", 0.0),
                    }
                )
            )
        return commands

    @api.model
    def default_get(self, fields_list):
        defaults = super().default_get(fields_list)
        requested_ids = self.env.context.get("default_payslip_ids") or []
        slips = self.env["hr.payslip"].browse(requested_ids).exists()
        if not slips:
            raise UserError(
                _("Start this preview from a payslip or a pay run.")
            )
        first = slips[0]
        journals = slips.mapped("journal_id")
        journal = journals[0] if len(journals) == 1 else False
        defaults.update(
            {
                "payslip_ids": [(6, 0, slips.ids)],
                "reference": slips._get_account_move_name(),
                "date": first.date or fields.Date.context_today(self),
                "journal_id": journal.id if journal else False,
                "company_id": first.company_id.id,
                "currency_id": first.company_id.currency_id.id,
            }
        )
        move_values = slips._get_account_move_vals(
            date=defaults["date"], journal=journal or False
        )
        defaults["line_ids"] = self._preview_line_commands(move_values)
        return defaults

    @api.onchange("date", "journal_id")
    def _onchange_recompute_lines(self):
        if not self.payslip_ids:
            return
        move_values = self.payslip_ids._get_account_move_vals(
            date=self.date, journal=self.journal_id or False
        )
        self.line_ids = [
            Command.clear(),
            *self._preview_line_commands(move_values),
        ]

    @api.depends("line_ids.debit", "line_ids.credit")
    def _compute_totals(self):
        for wizard in self:
            wizard.total_debit = sum(wizard.line_ids.mapped("debit"))
            wizard.total_credit = sum(wizard.line_ids.mapped("credit"))


class MockAccountMovePreviewLine(models.TransientModel):
    _name = "mock.account.move.line"
    _description = "Preview of Journal Entry Line"

    wizard_id = (
        fields.Many2one(
            comodel_name="mock.account.move.wizard",
            required=True,
            ondelete="cascade",
        )
    )
    sequence = fields.Integer(default=10)
    account_id = (
        fields.Many2one(
            comodel_name="account.account",
            string="Account",
            required=True,
        )
    )
    account_code = fields.Char(related="account_id.code", string="Code")
    partner_id = (
        fields.Many2one(
            comodel_name="res.partner",
            string="Partner",
        )
    )
    name = fields.Char(string="Label")
    debit = (
        fields.Monetary(
            string="Debit",
            currency_field="currency_id",
        )
    )
    credit = (
        fields.Monetary(
            string="Credit",
            currency_field="currency_id",
        )
    )
    currency_id = (
        fields.Many2one(
            related="wizard_id.currency_id",
            string="Currency",
        )
    )
