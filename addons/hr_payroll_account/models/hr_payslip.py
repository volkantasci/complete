# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import date_utils


def _account_type(account):
    """Return the account type code across Odoo 20 field naming."""
    return getattr(account, "account_type", None) or getattr(
        account, "internal_type", None
    )


class HrPayslipAccount(models.Model):
    _inherit = "hr.payslip"

    date = (
        fields.Date(
            string="Accounting Date",
            compute="_compute_accounting_date",
            store=True,
            readonly=False,
        )
    )
    journal_id = (
        fields.Many2one(
            comodel_name="account.journal",
            string="Salary Journal",
            related="struct_id.journal_id",
        )
    )
    move_id = (
        fields.Many2one(
            comodel_name="account.move",
            string="Journal Entry",
            readonly=True,
            copy=False,
            index=True,
        )
    )
    move_state = (
        fields.Selection(
            related="move_id.state",
            string="Entry Status",
        )
    )
    batch_payroll_move_lines = (
        fields.Boolean(
            related="company_id.batch_payroll_move_lines",
            string="Batch Payroll Journal Items",
        )
    )

    @api.depends(
        "date_to",
        "origin_payslip_id",
        "is_refund_payslip",
        "is_correction_payslip",
        "done_date",
    )
    def _compute_accounting_date(self):
        for slip in self:
            if not slip.date:
                slip.date = slip._get_default_accounting_date()

    def _get_default_accounting_date(self):
        """Fallback accounting date used when the user did not set one.

        Refund payslips default to their creation day, correction payslips
        to the validation day, and regular payslips to the end of the month
        of their period end.
        """
        self.ensure_one()
        if self.is_refund_payslip:
            created = self.create_date
            if created:
                return fields.Date.to_date(created)
            return fields.Date.context_today(self)
        if self.is_correction_payslip:
            done = self.done_date
            if done:
                return fields.Date.to_date(done)
            # A correction payslip takes its accounting date from the done
            # date; until it is validated the fallback stays empty so a later
            # done_date change fills it.
            return False
        if self.date_to:
            return date_utils.end_of(self.date_to, "month")
        return fields.Date.context_today(self)

    def _get_accounting_date(self):
        """Return the accounting date of this payslip.

        A user-set accounting date always wins; an empty one falls back to
        the default rule of the accounting-date field.
        """
        self.ensure_one()
        accounting_date = self.date or self._get_default_accounting_date()
        return accounting_date or fields.Date.context_today(self)

    def action_payslip_done(
        self,
    ):
        outcome = super().action_payslip_done()
        # Batch pay runs post one consolidated entry when the run is
        # validated; all other validations post a per-payslip entry.
        for slip in self:
            if slip.payslip_run_id and slip.company_id.batch_payroll_move_lines:
                continue
            slip._action_create_account_move()
        return outcome

    def action_payslip_cancel(
        self,
    ):
        for slip in self:
            move = slip.move_id
            if not move:
                continue
            if move.state == "posted":
                raise UserError(
                    _(
                        "Payslip '%(slip)s' cannot be cancelled while its "
                        "journal entry '%(move)s' is posted. Reverse or reset "
                        "that entry first, or use the Payslip Correction wizard.",
                        slip=slip.display_name,
                        move=move.display_name,
                    )
                )
            shared = self.search_count(
                [("move_id", "=", move.id), ("id", "!=", slip.id)]
            )
            if not shared:
                move.unlink()
        parent_result = super().action_payslip_cancel()
        return parent_result

    def _action_create_account_move(
        self,
    ):
        self.ensure_one()
        if self.move_id:
            return self.move_id
        move_vals = self._get_account_move_vals()
        created_move = self.env["account.move"].create(move_vals)
        self.move_id = created_move.id
        return created_move

    def _get_account_move_vals(self, date=None, journal=None, name=None):
        """Build account.move values for these payslips without persisting.

        A single payslip produces its own entry. Several payslips, as in a
        pay run validated in batch mode, aggregate into one consolidated
        entry. The same builder feeds the Preview of Journal Entry wizard.
        """
        if not self:
            return {}
        first = self[0]
        journal = journal or first.journal_id
        if not journal:
            raise UserError(
                _(
                    "Payslip '%(slip)s' has no salary journal on its pay "
                    "structure. Set one before building journal entries.",
                    slip=first.display_name,
                )
            )
        date = date or first._get_accounting_date()
        if len(self) > 1:
            lines = self._get_batch_move_line_values(date=date)
        else:
            lines = self._get_move_line_values(date=date)
        lines = self._append_adjustment_line(lines, journal=journal, slip=first)
        if not name:
            name = self._get_account_move_name()
        payload_lines = [
            Command.create(
                {key: value for key, value in line.items() if not key.startswith("_")}
            )
            for line in lines
        ]
        return {
            "journal_id": journal.id,
            "company_id": first.company_id.id,
            "date": date,
            "ref": name,
            "line_ids": payload_lines,
        }

    def _get_account_move_name(self):
        if len(self) == 1:
            slip = self
            period = fields.Date.to_string(slip.date_from) if slip.date_from else ""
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
        """Return one value dict per account.move.line of these payslips."""
        entries = []
        for slip in self:
            journal = slip.journal_id
            if not journal:
                raise UserError(
                    _(
                        "Cannot build the entry of payslip '%(slip)s': its "
                        "pay structure has no salary journal.",
                        slip=slip.display_name,
                    )
                )
            employee_bank = slip.employee_id._get_payroll_bank_account()
            for line in slip.line_ids.sorted("sequence"):
                rule = line.salary_rule_id
                amount = line.total
                if not amount or not (rule.account_debit or rule.account_credit):
                    continue
                label = line.name or rule.name
                employee = slip.employee_id
                partner = (
                    getattr(employee, "address_home_id", False)
                    or getattr(employee, "work_contact_id", False)
                    if rule.employee_move_line
                    else False
                )
                common = {
                    "name": label,
                    "partner_id": partner.id if partner else False,
                    "analytic_distribution": self._get_line_analytic_distribution(
                        line
                    )
                    or False,
                }
                sides = []
                if rule.account_debit:
                    sides.append((rule.account_debit, "debit"))
                if rule.account_credit:
                    sides.append((rule.account_credit, "credit"))
                for account, side in sides:
                    entry = dict(common)
                    entry["account_id"] = account.id
                    if side == "debit":
                        entry["debit"] = round(max(amount, 0.0), 2)
                        entry["credit"] = round(max(-amount, 0.0), 2)
                    else:
                        entry["debit"] = round(max(-amount, 0.0), 2)
                        entry["credit"] = round(max(amount, 0.0), 2)
                    is_payable = _account_type(account) == "liability_payable"
                    entry["employee_bank_account_id"] = (
                        employee_bank.id
                        if is_payable and employee_bank
                        else False
                    )
                    entry["_split_on_names"] = rule.split_move_lines
                    entry["_employee_line"] = rule.employee_move_line
                    entries.append(entry)
        return entries

    def _get_batch_move_line_values(self, date=None):
        """Merge equal account buckets into consolidated entry lines."""
        buckets = {}
        order = []
        for entry in self._get_move_line_values(date=date):
            split_on_names = entry.pop("_split_on_names", False)
            employee_line = entry.pop("_employee_line", False)
            distribution = tuple(
                sorted((entry.get("analytic_distribution") or {}).items())
            )
            bucket_key = (
                entry["account_id"],
                entry["partner_id"] if employee_line else False,
                entry["name"] if split_on_names else "",
                distribution,
                "debit" if entry.get("debit") else "credit",
            )
            if bucket_key not in buckets:
                buckets[bucket_key] = dict(entry)
                order.append(bucket_key)
                continue
            target = buckets[bucket_key]
            target["debit"] = round(
                target.get("debit", 0.0) + entry.get("debit", 0.0), 2
            )
            target["credit"] = round(
                target.get("credit", 0.0) + entry.get("credit", 0.0), 2
            )
            if not target.get("employee_bank_account_id"):
                target["employee_bank_account_id"] = entry.get(
                    "employee_bank_account_id"
                )
        return [buckets[bucket_key] for bucket_key in order]

    def _get_line_analytic_distribution(self, line):
        distribution = line.salary_rule_id.analytic_distribution
        if not distribution and line.version_id:
            distribution = line.version_id.analytic_distribution
        if not distribution:
            return False
        filtered = {key: value for key, value in distribution.items() if value}
        return filtered or False

    def _append_adjustment_line(self, lines, journal, slip):
        """Post any remaining imbalance to the journal default account."""
        debit_total = round(sum(line.get("debit", 0.0) for line in lines), 2)
        credit_total = round(sum(line.get("credit", 0.0) for line in lines), 2)
        difference = round(debit_total - credit_total, 2)
        if not difference:
            return lines
        default_account = journal.default_account_id
        if not default_account:
            raise UserError(
                _(
                    "The entry of payslip '%(slip)s' is off by %(delta)s and "
                    "salary journal '%(journal)s' has no default account for "
                    "the balancing entry. Set a default account or map the "
                    "salary rule accounts.",
                    slip=slip.display_name,
                    delta=abs(difference),
                    journal=journal.display_name,
                )
            )
        # Excess debits need a balancing credit, and excess credits need a
        # balancing debit, so the final entry sums to zero on both sides.
        lines.append(
            {
                "name": _("Adjustment Entry"),
                "account_id": default_account.id,
                "debit": round(max(-difference, 0.0), 2),
                "credit": round(max(difference, 0.0), 2),
                "partner_id": False,
                "analytic_distribution": False,
                "employee_bank_account_id": False,
            }
        )
        return lines

    def action_open_move(self):
        self.ensure_one()
        if not self.move_id:
            raise UserError(
                _(
                    "Payslip '%(slip)s' has no journal entry yet. Validate "
                    "it before opening the entry.",
                    slip=self.display_name,
                )
            )
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.move_id.id,
            "view_mode": "form",
        }

    def action_preview_account_move(self):
        """Open the Preview of Journal Entry wizard without saving."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Preview of Journal Entry"),
            "res_model": "mock.account.move.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_payslip_ids": self.ids},
        }
