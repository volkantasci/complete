# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError


def _account_type(account):
    """Return the account type code across Odoo 20 field naming."""
    return getattr(account, "account_type", None) or getattr(
        account, "internal_type", None
    )


class HrPayslipAccount(models.Model):
    _inherit = "hr.payslip"

    date = fields.Date(
        string="Accounting Date",
        compute="_compute_accounting_date",
        store=True,
        readonly=False,
    )
    journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Salary Journal",
        related="struct_id.journal_id",
    )
    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Journal Entry",
        readonly=True,
        copy=False,
        index=True,
    )
    move_state = fields.Selection(
        related="move_id.state",
        string="Entry Status",
    )
    batch_payroll_move_lines = fields.Boolean(
        related="company_id.batch_payroll_move_lines",
        string="Batch Payroll Journal Items",
    )

    @api.depends("date_to")
    def _compute_accounting_date(self):
        for slip in self:
            if not slip.date:
                slip.date = slip.date_to or fields.Date.context_today(self)

    # ------------------------------------------------------------------
    # Lifecycle hooks
    # ------------------------------------------------------------------
    def action_payslip_done(self):
        res = super().action_payslip_done()
        # Batch pay runs post one consolidated entry at run validation;
        # every other validation posts a per-payslip entry.
        for slip in self:
            if slip.payslip_run_id and slip.company_id.batch_payroll_move_lines:
                continue
            slip._action_create_account_move()
        return res

    def action_payslip_cancel(self):
        for slip in self:
            move = slip.move_id
            if move:
                if move.state == "posted":
                    raise UserError(_(
                        "You cannot cancel payslip '%(slip)s' because its "
                        "journal entry '%(move)s' is already posted. Reverse "
                        "or reset the journal entry first, or use the Payslip "
                        "Correction wizard.",
                        slip=slip.display_name,
                        move=move.display_name,
                    ))
                others = self.search_count(
                    [("move_id", "=", move.id), ("id", "!=", slip.id)]
                )
                if not others:
                    move.unlink()
        return super().action_payslip_cancel()

    def _action_create_account_move(self):
        self.ensure_one()
        if self.move_id:
            return self.move_id
        vals = self._get_account_move_vals()
        move = self.env["account.move"].create(vals)
        self.move_id = move.id
        return move

    # ------------------------------------------------------------------
    # Journal entry builder (also feeds the Preview of Journal Entry)
    # ------------------------------------------------------------------
    def _get_account_move_vals(self, date=None, journal=None, name=None):
        """Return the account.move values for these payslips.

        One payslip produces its own journal entry; several payslips (a
        pay run validated in batch mode) are aggregated into a single
        consolidated entry. Nothing is written to the database: the same
        builder feeds the Preview of Journal Entry wizard.
        """
        if not self:
            return {}
        first = self[0]
        journal = journal or first.journal_id
        if not journal:
            raise UserError(_(
                "No salary journal is set on the pay structure of payslip "
                "'%(slip)s'. Configure one on the pay structure before "
                "creating journal entries.",
                slip=first.display_name,
            ))
        date = date or first.date or fields.Date.context_today(self)
        if len(self) > 1:
            lines = self._get_batch_move_line_values(date=date)
        else:
            lines = self._get_move_line_values(date=date)
        lines = self._append_adjustment_line(lines, journal=journal, slip=first)
        if not name:
            name = self._get_account_move_name()
        return {
            "journal_id": journal.id,
            "company_id": first.company_id.id,
            "date": date,
            "ref": name,
            "line_ids": [
                Command.create({k: v for k, v in line.items() if not k.startswith("_")})
                for line in lines
            ],
        }

    def _get_account_move_name(self):
        if len(self) == 1:
            slip = self
            period = (
                fields.Date.to_string(slip.date_from) if slip.date_from else ""
            )
            return _(
                "Payslip %(employee)s %(period)s",
                employee=slip.employee_id.name,
                period=period,
            )
        runs = self.mapped("payslip_run_id")
        if len(runs) == 1:
            return runs.name
        return _(
            "Payroll Batch %(company)s",
            company=self[0].company_id.name,
        )

    def _get_move_line_values(self, date=None):
        """Return one dict per account.move.line for the payslip lines."""
        values = []
        for slip in self:
            journal = slip.journal_id
            if not journal:
                raise UserError(_(
                    "No salary journal is set on the pay structure of "
                    "payslip '%(slip)s'. Configure one on the pay structure "
                    "before creating journal entries.",
                    slip=slip.display_name,
                ))
            employee_bank = slip.employee_id._get_payroll_bank_account()
            for line in slip.line_ids.sorted("sequence"):
                rule = line.salary_rule_id
                amount = line.total
                if not amount or not (rule.account_debit or rule.account_credit):
                    continue
                label = line.name or rule.name
                partner = (
                    slip.employee_id.address_home_id
                    if rule.employee_move_line
                    else False
                )
                common = {
                    "name": label,
                    "partner_id": partner.id if partner else False,
                    "analytic_distribution": self._get_line_analytic_distribution(
                        line
                    ) or False,
                }
                sides = []
                if rule.account_debit:
                    sides.append((rule.account_debit, "debit"))
                if rule.account_credit:
                    sides.append((rule.account_credit, "credit"))
                for account, side in sides:
                    value = dict(common)
                    value["account_id"] = account.id
                    if side == "debit":
                        value["debit"] = round(max(amount, 0.0), 2)
                        value["credit"] = round(max(-amount, 0.0), 2)
                    else:
                        value["debit"] = round(max(-amount, 0.0), 2)
                        value["credit"] = round(max(amount, 0.0), 2)
                    is_payable = _account_type(account) == "liability_payable"
                    value["employee_bank_account_id"] = (
                        employee_bank.id if is_payable and employee_bank else False
                    )
                    value["_split_on_names"] = rule.split_move_lines
                    value["_employee_line"] = rule.employee_move_line
                    values.append(value)
        return values

    def _get_batch_move_line_values(self, date=None):
        """Aggregate identical buckets into one consolidated entry."""
        groups = {}
        order = []
        for value in self._get_move_line_values(date=date):
            split_on_names = value.pop("_split_on_names", False)
            employee_line = value.pop("_employee_line", False)
            distribution = tuple(
                sorted((value.get("analytic_distribution") or {}).items())
            )
            key = (
                value["account_id"],
                value["partner_id"] if employee_line else False,
                value["name"] if split_on_names else "",
                distribution,
                "debit" if value.get("debit") else "credit",
            )
            if key not in groups:
                groups[key] = dict(value)
                order.append(key)
            else:
                target = groups[key]
                target["debit"] = round(
                    target.get("debit", 0.0) + value.get("debit", 0.0), 2
                )
                target["credit"] = round(
                    target.get("credit", 0.0) + value.get("credit", 0.0), 2
                )
                if not target.get("employee_bank_account_id"):
                    target["employee_bank_account_id"] = value.get(
                        "employee_bank_account_id"
                    )
        return [groups[key] for key in order]

    def _get_line_analytic_distribution(self, line):
        distribution = line.salary_rule_id.analytic_distribution
        if not distribution and line.version_id:
            distribution = line.version_id.analytic_distribution
        if not distribution:
            return False
        cleaned = {key: value for key, value in distribution.items() if value}
        return cleaned or False

    def _append_adjustment_line(self, lines, journal, slip):
        """Post any imbalance to the salary journal default account."""
        debit_total = round(sum(line.get("debit", 0.0) for line in lines), 2)
        credit_total = round(sum(line.get("credit", 0.0) for line in lines), 2)
        delta = round(debit_total - credit_total, 2)
        if not delta:
            return lines
        if not journal.default_account_id:
            raise UserError(_(
                "The journal entry of payslip '%(slip)s' is out of balance "
                "by %(delta)s and the salary journal '%(journal)s' has no "
                "default account for the adjustment entry. Set a default "
                "account on the journal or map the salary rule accounts.",
                slip=slip.display_name,
                delta=delta,
                journal=journal.display_name,
            ))
        lines.append({
            "name": _("Adjustment Entry"),
            "account_id": journal.default_account_id.id,
            "debit": delta if delta > 0 else 0.0,
            "credit": -delta if delta < 0 else 0.0,
            "partner_id": False,
            "analytic_distribution": False,
            "employee_bank_account_id": False,
        })
        return lines

    def action_open_move(self):
        self.ensure_one()
        if not self.move_id:
            raise UserError(_(
                "Payslip '%(slip)s' has no journal entry yet. Validate it "
                "first to create one.",
                slip=self.display_name,
            ))
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.move_id.id,
            "view_mode": "form",
        }

    def action_preview_account_move(self):
        """Open the Preview of Journal Entry wizard without persisting."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Preview of Journal Entry"),
            "res_model": "mock.account.move.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_payslip_ids": self.ids},
        }
