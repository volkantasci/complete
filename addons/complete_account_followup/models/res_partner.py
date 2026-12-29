# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.tools import float_round


class ResPartner(models.Model):
    _inherit = "res.partner"

    followup_total_due = fields.Monetary(
        string="Follow-up Total Due",
        compute="_compute_followup_totals",
        currency_field="followup_currency_id",
        help="Open receivable amount of the partner, excluding partners with a no-follow "
             "credit control policy.",
    )
    followup_total_overdue = fields.Monetary(
        string="Follow-up Total Overdue",
        compute="_compute_followup_totals",
        currency_field="followup_currency_id",
        help="Open receivable amount whose due date has passed.",
    )
    followup_currency_id = fields.Many2one(
        "res.currency",
        string="Follow-up Currency",
        compute="_compute_followup_totals",
    )
    followup_last_reminder_date = fields.Date(
        string="Last Reminder",
        compute="_compute_followup_totals",
        help="Date of the latest credit control line sent to the partner.",
    )
    followup_overdue_invoice_count = fields.Integer(
        string="Overdue Invoices",
        compute="_compute_followup_totals",
    )
    followup_status = fields.Selection(
        selection=[
            ("none", "No Follow-up"),
            ("ok", "Up to date"),
            ("overdue", "Overdue"),
        ],
        string="Follow-up Status",
        compute="_compute_followup_totals",
        help="Overdue when the partner has an open receivable past its due date and is not "
             "excluded by a no-follow policy.",
    )

    def _followup_receivable_domain(self, company, date=None):
        """Open receivable journal items of the partner in the company."""
        self.ensure_one()
        domain = [
            ("partner_id", "=", self.id),
            ("account_id.account_type", "=", "asset_receivable"),
            ("parent_state", "=", "posted"),
            ("reconciled", "=", False),
            ("company_id", "=", company.id),
        ]
        if date:
            domain.append(("date", "<=", date))
        return domain

    def _followup_currency(self, company):
        self.ensure_one()
        if company.currency_id:
            return company.currency_id
        return self.env.company.currency_id

    def _followup_excluded(self):
        self.ensure_one()
        return bool(self.credit_policy_id.do_nothing)

    def _compute_followup_totals(self):
        Line = self.env["account.move.line"]
        CreditLine = self.env["credit.control.line"]
        today = fields.Date.context_today(self)
        for partner in self:
            company = partner.company_id or self.env.company
            partner.followup_currency_id = partner._followup_currency(company)
            if partner._followup_excluded():
                partner.followup_total_due = 0.0
                partner.followup_total_overdue = 0.0
                partner.followup_overdue_invoice_count = 0
                partner.followup_status = "none"
            else:
                lines = Line.search(partner._followup_receivable_domain(company))
                due = sum(lines.mapped("amount_residual"))
                overdue_lines = lines.filtered(
                    lambda line: line.date_maturity and line.date_maturity < today
                )
                overdue = sum(overdue_lines.mapped("amount_residual"))
                partner.followup_total_due = float_round(due, precision_digits=2)
                partner.followup_total_overdue = float_round(overdue, precision_digits=2)
                partner.followup_overdue_invoice_count = len(
                    overdue_lines.mapped("move_id")
                )
                partner.followup_status = "overdue" if overdue > 0.0 else "ok"
            sent = CreditLine.search(
                [
                    ("partner_id", "=", partner.id),
                    ("company_id", "=", company.id),
                    ("state", "=", "sent"),
                    ("date_sent", "!=", False),
                ],
                order="date_sent desc, id desc",
                limit=1,
            )
            partner.followup_last_reminder_date = sent.date_sent or False

    @api.model
    def action_followup_send_reminder(self, partner_ids=None):
        """Open the reminder wizard for the partners in the current selection."""
        if partner_ids is None:
            partner_ids = self.env.context.get("active_ids", [])
        partners = self.browse(partner_ids)
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Send Reminder"),
            "res_model": "complete.followup.reminder.wizard",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {
                "default_partner_ids": [(6, 0, partners.ids)],
            },
        }
