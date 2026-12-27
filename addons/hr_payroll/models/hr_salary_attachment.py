# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, api, fields, models  #
from odoo.exceptions import UserError, ValidationError  #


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
    allowed_rule_ids = fields.Many2many(
        "hr.salary.rule", compute="_compute_allowed_rule_ids"  #
    )  #
    salary_rule_warning = fields.Char(compute="_compute_salary_rule_warning")  #
    similar_attachment_warning = fields.Text(
        compute="_compute_similar_attachment_warning"  #
    )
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
    payment_ids = fields.One2many(  #
        "hr.payslip.attachment.payment", "attachment_id", string="Payments"  #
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

    _REBUILD_TRIGGER_FIELDS = (  #
        "amount", "description", "date_start", "date_end", "date_estimated_end",  #
        "employee_id", "salary_rule_id", "state", "is_recurring",  #
    )

    def _get_currency(self):  #
        self.ensure_one()
        return self.company_id.currency_id or self.env.company.currency_id  #

    @api.depends("amount", "paid_amount")  #
    def _compute_remaining_amount(self):  #
        for attachment in self:  #
            currency = attachment._get_currency()  #
            remaining = (attachment.amount or 0.0) - (attachment.paid_amount or 0.0)  #
            if currency:  #
                remaining = currency.round(remaining)  #
            attachment.remaining_amount = max(remaining, 0.0)  #

    def _compute_remaining_time(self):  #
        for attachment in self:  #
            if attachment.state == "2_close":  #
                attachment.remaining_time = self.env._("Done")  #
            else:
                attachment.remaining_time = self.env._(  #
                    "%(amount).2f remaining", amount=attachment.remaining_amount  #
                )

    @api.depends("payslip_ids", "payslip_ids.state")  #
    def _compute_payslip_count(self):  #
        for attachment in self:  #
            attachment.payslip_count = len(attachment.payslip_ids)  #
            attachment.has_done_payslip = bool(  #
                attachment.payslip_ids.filtered(  #
                    lambda payslip: payslip.state in ("validated", "paid")  #
                )
            )

    def _compute_salary_rule_warning(self):  #
        for attachment in self:  #
            if attachment.salary_rule_id and not attachment.salary_rule_id.input_usage_payslip:  #
                attachment.salary_rule_warning = self.env._(  #
                    "The salary rule is not configured as a payslip input."  #
                )
            else:
                attachment.salary_rule_warning = False  #

    @api.depends("employee_id", "employee_id.version_id.structure_type_id")  #
    def _compute_allowed_rule_ids(self):  #
        context_types = self.env.context.get("allowed_structure_type_ids")  #
        default_type = self.env.context.get("default_structure_type_id")  #
        for attachment in self:  #
            stype = (  #
                attachment.employee_id.version_id.structure_type_id  #
                if attachment.employee_id  #
                else self.env["hr.payroll.structure.type"].browse(default_type)  #
            )  #
            if not stype and context_types:  #
                stype = self.env["hr.payroll.structure.type"].browse(context_types)  #
            rules = self.env["hr.salary.rule"].search([("input_usage_payslip", "=", True)])  #
            if stype:  #
                rules = rules.filtered(  #
                    lambda r, s=stype: not r.struct_ids or bool(r.struct_ids & s.struct_ids)  #
                )  #
            attachment.allowed_rule_ids = rules  #

    @api.depends("employee_id", "salary_rule_id", "state")  #
    def _compute_similar_attachment_warning(self):  #
        for attachment in self:  #
            if not attachment.employee_id or not attachment.salary_rule_id:  #
                attachment.similar_attachment_warning = False  #
                continue
            similar = self.search_count([  #
                ("id", "!=", attachment.id),  #
                ("employee_id", "=", attachment.employee_id.id),  #
                ("salary_rule_id", "=", attachment.salary_rule_id.id),  #
                ("state", "=", "1_open"),  #
            ])
            if similar:  #
                attachment.similar_attachment_warning = self.env._(
                    "Warning: the payslip line for %(rule)s on %(employee)s may "  #
                    "disappear. Another running adjustment already uses this rule; "  #
                    "consider a one-time adjustment instead.",  #
                    rule=attachment.salary_rule_id.display_name,  #
                    employee=attachment.employee_id.display_name,  #
                )
            else:  #
                attachment.similar_attachment_warning = False  #

    def _compute_has_similar_attachment(self):  #
        for attachment in self:  #
            if not attachment.employee_id or not attachment.salary_rule_id:  #
                attachment.has_similar_attachment = False  #
                continue
            attachment.has_similar_attachment = bool(self.search_count([  #
                ("id", "!=", attachment.id),  #
                ("employee_id", "=", attachment.employee_id.id),  #
                ("salary_rule_id", "=", attachment.salary_rule_id.id),  #
                ("state", "=", "1_open"),  #
            ]))

    def _compute_is_seized(self):  #
        seized_codes = {"CHILD_SUPPORT", "ATTACH_SALARY", "ASSIG_SALARY"}  #
        for attachment in self:  #
            attachment.is_seized = attachment.salary_rule_id.code in seized_codes  #

    @api.constrains("date_start", "date_end")  #
    def _check_dates(self):  #
        for attachment in self:  #
            if attachment.date_start and attachment.date_end and (  #
                attachment.date_start > attachment.date_end  #
            ):
                raise ValidationError(
                    self.env._("The adjustment end date cannot precede its start date.")  #
                )

    def _check_typed_salary_inputs(self, employees, rules, exclude=None):  #
        """Refuse adjustment when typed non-zero payslip inputs exist on the rule."""
        if not employees or not rules:  #
            return True
        domain = [
            ("employee_id", "in", employees.ids),  #
            ("salary_rule_id", "in", rules.ids),  #
            ("payslip_id.state", "in", ("draft", "validated")),  #
            ("salary_attachment_id", "=", False),  #
            ("amount", "!=", 0.0),  #
        ]
        inputs = self.env["hr.payslip.input"].sudo().search(domain)  #
        payslips = inputs.mapped("payslip_id")  #
        if payslips:  #
            raise UserError(
                self.env._(
                    "The rule '%(rule)s' already has a typed amount on these payslips: "  #
                    "%(payslips)s. Use a one-time adjustment on those payslips instead, "  #
                    "or wait until they are paid.",  #
                    rule=", ".join(rules.mapped("display_name")),  #
                    payslips=", ".join(payslips.mapped("display_name")),  #
                )
            )
        return True

    @api.model_create_multi
    def create(self, vals_list):  #
        attachments = super().create(vals_list)  #
        for attachment in attachments:  #
            attachment._check_typed_salary_inputs(
                attachment.employee_id, attachment.salary_rule_id  #
            )
        return attachments

    def write(self, vals):  #
        if "employee_id" in vals or "salary_rule_id" in vals:  #
            for attachment in self:  #
                employee = (  #
                    self.env["hr.employee"].browse(vals["employee_id"])  #
                    if "employee_id" in vals  #
                    else attachment.employee_id  #
                )
                rule = (  #
                    self.env["hr.salary.rule"].browse(vals["salary_rule_id"])  #
                    if "salary_rule_id" in vals  #
                    else attachment.salary_rule_id  #
                )
                attachment._check_typed_salary_inputs(employee, rule)  #
        trigger = any(key in vals for key in self._REBUILD_TRIGGER_FIELDS)  #
        employees_before = self.mapped("employee_id")  #
        result = super().write(vals)  #
        if trigger:  #
            employees = employees_before | self.mapped("employee_id")  #
            draft_slips = self.env["hr.payslip"].sudo().search([  #
                ("employee_id", "in", employees.ids),  #
                ("state", "=", "draft"),  #
            ])
            for slip in draft_slips:  #
                slip._sync_salary_attachments()  #
            if draft_slips:  #
                draft_slips.compute_sheet()  #
        return result

    def action_close(self):  #
        self.write({"state": "2_close"})  #
        return True

    def action_open(self):  #
        self.write({"state": "1_open"})  #
        return True

    def unlink(self):  #
        """R13/A32: deleting a running adjustment closes it first (end date today).

        Running adjustments are closed through :meth:`action_close_and_unlink`
        in one call; adjustments in other states are unlinked directly.
        """
        if self.env.context.get("payslip_skip_close_and_unlink"):  #
            return super().unlink()  #
        running = self.filtered(lambda attachment: attachment.state == "1_open")  #
        if running:  #
            running.action_close_and_unlink()  #
            remaining = self - running  #
            if remaining:  #
                return remaining.with_context(  #
                    payslip_skip_close_and_unlink=True  #
                ).unlink()  #
            return True  #
        return super().unlink()  #

    def action_close_and_unlink(self):  #
        """Close running adjustments (end date today) and delete them."""
        today = fields.Date.context_today(self)  #
        for attachment in self:  #
            if attachment.state == "1_open":  #
                vals = {"state": "2_close", "date_end": today}  #
                if attachment.date_start and attachment.date_start > today:  #
                    vals["date_end"] = attachment.date_start  #
                attachment.write(vals)  #
        return self.with_context(payslip_skip_close_and_unlink=True).unlink()  #

    def action_open_payslips(self):  #
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Payslips"),  #
            "res_model": "hr.payslip",
            "view_mode": "list,form",
            "domain": [("salary_attachment_ids", "in", self.ids)],  #
        }

    def _get_active_amount(self):  #
        self.ensure_one()
        if self.state != "1_open":  #
            return 0.0
        return max(self.remaining_amount, 0.0)  #

    def _get_payment_amount(self, total_amount):  #
        self.ensure_one()
        return min(max(total_amount or 0.0, 0.0), self._get_active_amount())  #

    def _is_rounding_residue_zero(self, total_amount):  #
        """True when the difference is only a currency-rounding residue."""
        self.ensure_one()
        currency = self._get_currency()  #
        difference = (total_amount or 0.0) - self._get_active_amount()  #
        if currency:  #
            return currency.round(difference) <= 0.0  #
        return round(difference, 2) <= 0.0  #

    def _check_overpayment(self, total_amount):  #
        self.ensure_one()
        if (  #
            total_amount and total_amount > 0  #
            and not self._is_rounding_residue_zero(total_amount)  #
        ):
            raise UserError(
                self.env._(
                    "The payment of %(payment)s for adjustment '%(description)s' exceeds "  #
                    "the remaining amount %(remaining)s (overpayment).",  #
                    payment=total_amount,  #
                    description=self.description or self.salary_rule_id.display_name,  #
                    remaining=self.remaining_amount,  #
                )
            )
        return True

    def record_payment(self, payslip, total_amount):  #
        """Record the amount withheld by a validated payslip on this adjustment."""
        for attachment in self:  #
            attachment._check_overpayment(total_amount)  #
            payment = attachment._get_payment_amount(total_amount)  #
            if payment <= 0:  #
                continue
            attachment.paid_amount = round(attachment.paid_amount + payment, 4)  #
            if payslip:  #
                attachment.write({"payslip_ids": [Command.link(payslip.id)]})  #
                self.env["hr.payslip.attachment.payment"].create({  #
                    "attachment_id": attachment.id,  #
                    "payslip_id": payslip.id,  #
                    "amount": payment,  #
                })
            if not attachment.is_recurring and attachment.remaining_amount <= 0:  #
                attachment.write({"state": "2_close"})  #
        return True

    def _reverse_payment(self, payment):  #
        """Give a previously recorded payment back and reopen when due."""
        for attachment in self:  #
            paid = round(attachment.paid_amount - (payment.amount or 0.0), 4)  #
            attachment.paid_amount = max(paid, 0.0)  #
            currency = attachment._get_currency()  #
            remaining = (attachment.amount or 0.0) - attachment.paid_amount  #
            due = currency.round(remaining) > 0 if currency else remaining > 0  #
            if attachment.state == "2_close" and due:  #
                attachment.write({"state": "1_open"})  #
        return True

    @api.model
    def action_open_generate_wizard(self):  #
        """R43: New on the adjustment list opens the multi-employee wizard."""
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Generate Payslip Adjustments"),  #
            "res_model": "hr.salary.attachment.generate.multi.wizard",  #
            "view_mode": "form",  #
            "views": [[False, "form"]],  #
            "target": "new",  #
        }

    @api.model
    def get_import_templates(self):  #
        return [{
            "value": self.env._("Import Payslip Adjustments"),  #
            "template": "/hr_payroll/static/xls/hr_salary_attachment.xlsx",  #
        }]

    def _resolve_import_rule(self, employee_name, rule_name):  #
        """Resolve a unique usable salary rule for the employee's structure type."""
        if not employee_name or not rule_name:  #
            return None
        employees = self.env["hr.employee"].with_context(active_test=False).search([  #
            ("name", "=", employee_name),  #
        ], limit=2)  #
        if len(employees) != 1:  #
            return None
        employee = employees  #
        version = employee.version_id  #
        stype = version.structure_type_id if version else False  #
        rules = self.env["hr.salary.rule"].search([  #
            ("input_usage_payslip", "=", True),  #
            ("name", "=", rule_name),  #
        ])
        usable = rules.filtered(  #
            lambda rule, stype=stype: not rule.struct_ids  #
            or bool(stype and rule.struct_ids & stype.struct_ids)  #
        )
        if len(usable) == 1:  #
            return usable  #
        return None

    def load(self, fields, data):  #
        """Resolve (employee, rule name) rows to the unique usable rule id.

        Rows whose employee and rule names resolve to exactly one usable rule
        are imported through ``salary_rule_id/.id``; the original name column is
        replaced so the ORM never sees both a name and an id for the same field.
        Unresolved (ambiguous or unknown) rows keep the standard name import.
        """
        field_names = [  #
            f if isinstance(f, str) else "/".join(str(x) for x in f) for f in fields  #
        ]
        employee_index = next(  #
            (  #
                i for i, name in enumerate(field_names)  #
                if name in ("employee_id", "employee_id/id")  #
            ),
            None,
        )
        rule_index = next(  #
            (i for i, name in enumerate(field_names) if name == "salary_rule_id"),  #
            None,
        )
        if employee_index is None or rule_index is None:  #
            return super().load(fields, data)  #
        if not data:  #
            return super().load(fields, data)  #
        id_fields = [  #
            "salary_rule_id/.id" if name == "salary_rule_id" else name  #
            for name in field_names  #
        ]
        resolved = []  #
        unresolved = []  #
        for index, row in enumerate(data):  #
            row = list(row)  #
            employee_name = row[employee_index] if employee_index < len(row) else ""  #
            rule_name = row[rule_index] if rule_index < len(row) else ""  #
            rule = self._resolve_import_rule(employee_name, rule_name)  #
            if rule:  #
                row[rule_index] = str(rule.id)  #
                resolved.append((index, row))  #
            else:  #
                # Fall back to the standard name import for unresolved rows.
                unresolved.append((index, row))  #
        results = []  #
        if resolved:  #
            raw = super().load(id_fields, [row for _i, row in resolved])  #
            results.extend(zip([i for i, _row in resolved], raw.get("ids") or [], strict=False))  #
            results_messages = raw.get("messages") or []  #
        else:  #
            results_messages = []  #
        if unresolved:  #
            raw = super().load(fields, [row for _i, row in unresolved])  #
            unresolved_ids = raw.get("ids") or []  #
            results.extend(  #
                zip([i for i, _row in unresolved], unresolved_ids, strict=False)  #
            )  #
            results_messages.extend(raw.get("messages") or [])  #
        if not resolved and not unresolved:  #
            return super().load(fields, data)  #
        results.sort(key=lambda pair: pair[0])  #
        ids = [record_id for _i, record_id in results]  #
        return {"ids": ids, "messages": results_messages, "nextrow": 0}  #

