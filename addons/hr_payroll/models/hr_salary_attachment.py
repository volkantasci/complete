# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, api, fields, models  #
from odoo.exceptions import ValidationError  #


class HrSalaryAttachment(models.Model):  #
    _name = "hr.salary.attachment"  #
    _description = "Payslip Adjustment"  #
    _inherit = ["mail.thread"]
    _order = "sequence, id"

    sequence = fields.Integer(default=10)  #
    employee_id = fields.Many2one("hr.employee", required=True, index=True, tracking=True)  #
    company_id = fields.Many2one(
        "res.company",
        required=True,
        index=True,
        default=lambda self: self.env.company,  #
    )
    currency_id = fields.Many2one(  #
        related="company_id.currency_id", store=True, string="Currency"  #
    )
    description = fields.Char(string="Payslip Description")  #
    structure_type_id = fields.Many2one(  #
        "hr.payroll.structure.type",
        related="employee_id.version_id.structure_type_id",  #
        string="Structure Type",
    )
    salary_rule_id = fields.Many2one(  #
        "hr.salary.rule",
        required=True,
        ondelete="restrict",
        domain="[('input_usage_payslip', '=', True)]",  #
    )
    user_instructions = fields.Html(related="salary_rule_id.user_instructions")  #
    salary_rule_warning = fields.Char(compute="_compute_salary_rule_warning")  #
    is_recurring = fields.Boolean(string="Repeat", default=False, tracking=True)  #
    amount = fields.Float(
        required=True, digits="Payroll Rate", tracking=True  #
    )
    paid_amount = fields.Float(digits="Payroll Rate", tracking=True)  #
    remaining_amount = fields.Float(  #
        compute="_compute_remaining_amount", store=True, digits="Payroll Rate"  #
    )
    remaining_time = fields.Char(compute="_compute_remaining_time")  #
    date_start = fields.Date(
        required=True,
        default=lambda self: fields.Date.context_today(self),  #
        tracking=True,
    )
    date_estimated_end = fields.Date()  #
    date_end = fields.Date(tracking=True)  #
    state = fields.Selection(
        selection=[("1_open", "Running"), ("2_close", "Done")],  #
        string="Status",
        default="1_open",
        tracking=True,
    )
    payslip_ids = fields.Many2many(  #
        "hr.payslip",
        "hr_payslip_hr_salary_attachment_rel",  #
        "salary_attachment_id",
        "payslip_id",
        string="Payslips",
    )
    payslip_count = fields.Integer(compute="_compute_payslip_count")  #
    has_done_payslip = fields.Boolean(compute="_compute_payslip_count")  #
    attachment = fields.Binary(string="Attachment", attachment=True)  #
    attachment_name = fields.Char(string="Attachment Name")  #
    has_similar_attachment = fields.Boolean(compute="_compute_has_similar_attachment")  #
    has_similar_attachment_warning = fields.Boolean(  #
        related="has_similar_attachment"  #
    )
    is_seized = fields.Boolean(compute="_compute_is_seized")  #
    beneficiary_bank_account_id = fields.Many2one(  #
        "res.partner.bank", string="Beneficiary Bank Account"  #
    )
    allow_out_payment = fields.Boolean(string="Allow Out Of Payroll Payment")  #

    _amount_positive = models.Constraint(  #
        "CHECK (amount > 0)",
        "The adjustment amount must be strictly positive.",  #
    )
    _remaining_positive = models.Constraint(  #
        "CHECK (remaining_amount >= 0)",  #
        "The remaining adjustment amount cannot be negative.",  #
    )
    _dates_order = models.Constraint(  #
        "CHECK (date_start IS NULL OR date_end IS NULL OR date_start <= date_end)",  #
        "The adjustment start date must be earlier than or equal to its end date.",  #
    )

    @api.depends("amount", "paid_amount")  #
    def _compute_remaining_amount(self):  #
        for attachment in self:
            attachment.remaining_amount = attachment.amount - attachment.paid_amount  #

    def _compute_remaining_time(self):  #
        for attachment in self:
            if attachment.state == "2_close":  #
                attachment.remaining_time = self.env._("Done")  #
            else:
                attachment.remaining_time = self.env._(  #
                    "%(amount).2f remaining", amount=attachment.remaining_amount  #
                )

    @api.depends("payslip_ids", "payslip_ids.state")  #
    def _compute_payslip_count(self):  #
        for attachment in self:
            attachment.payslip_count = len(attachment.payslip_ids)  #
            attachment.has_done_payslip = bool(  #
                attachment.payslip_ids.filtered(  #
                    lambda payslip: payslip.state in ("validated", "paid")  #
                )
            )

    def _compute_salary_rule_warning(self):  #
        for attachment in self:
            if attachment.salary_rule_id and not attachment.salary_rule_id.input_usage_payslip:  #
                attachment.salary_rule_warning = self.env._(  #
                    "The salary rule is not configured as a payslip input."  #
                )
            else:
                attachment.salary_rule_warning = False  #

    def _compute_has_similar_attachment(self):  #
        for attachment in self:
            if not attachment.employee_id or not attachment.salary_rule_id:  #
                attachment.has_similar_attachment = False  #
                continue
            attachment.has_similar_attachment = bool(self.search_count([  #
                ("id", "!=", attachment.id),
                ("employee_id", "=", attachment.employee_id.id),  #
                ("salary_rule_id", "=", attachment.salary_rule_id.id),  #
                ("state", "=", "1_open"),
            ]))

    def _compute_is_seized(self):
        seized_codes = {"CHILD_SUPPORT", "ATTACH_SALARY", "ASSIG_SALARY"}  #
        for attachment in self:
            attachment.is_seized = attachment.salary_rule_id.code in seized_codes  #

    @api.constrains("date_start", "date_end")  #
    def _check_dates(self):
        for attachment in self:
            if attachment.date_start and attachment.date_end and (  #
                attachment.date_start > attachment.date_end  #
            ):
                raise ValidationError(
                    self.env._("The adjustment end date cannot precede its start date.")  #
                )

    def action_close(self):
        self.write({"state": "2_close"})  #
        return True

    def action_open(self):
        self.write({"state": "1_open"})  #
        return True

    def action_open_payslips(self):  #
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Payslips"),  #
            "res_model": "hr.payslip",
            "view_mode": "list,form",
            "domain": [("salary_attachment_ids", "in", self.ids)],  #
        }

    def _get_active_amount(self):
        self.ensure_one()
        if self.state != "1_open":
            return 0.0
        return max(self.remaining_amount, 0.0)  #

    def _get_payment_amount(self, total_amount):  #
        self.ensure_one()
        return min(max(total_amount or 0.0, 0.0), self._get_active_amount())  #

    def record_payment(self, payslip, total_amount):  #
        """Record the amount withheld by a validated payslip on this adjustment."""  #
        for attachment in self:
            payment = attachment._get_payment_amount(total_amount)  #
            if payment <= 0:
                continue
            attachment.paid_amount += payment  #
            if payslip:
                attachment.write({"payslip_ids": [Command.link(payslip.id)]})  #
            if not attachment.is_recurring and attachment.remaining_amount <= 0:  #
                attachment.write({"state": "2_close"})  #
        return True
