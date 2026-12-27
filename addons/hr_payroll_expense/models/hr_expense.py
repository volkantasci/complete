# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import ast

from odoo import api, fields, models

_SYNC_VALID_FIELDS = {
    "total_amount",
    "total_amount_currency",
    "amount",
    "price_unit",
    "quantity",
    "currency_id",
    "product_id",
    "employee_id",
    "payment_mode",
    "refund_in_payslip",
    "state",
    "approval_state",
}


def _account_type(account):
    """Read the account type code from Odoo 20's field naming."""
    direct = getattr(account, "account_type", None)
    return direct or getattr(account, "internal_type", None)


class HrExpensePayslip(models.Model):
    _inherit = "hr.expense"

    payment_mode = fields.Selection(
        selection_add=[("payslip_account", "Employee (Payslip)")],
        ondelete={"payslip_account": "set default"},
    )
    refund_in_payslip = (
        fields.Boolean(
            string="Reimburse In Next Payslip",
            copy=False,
            help="Put this expense onto the employee's next computed payslip.",
        )
    )
    payslip_id = (
        fields.Many2one(
            comodel_name="hr.payslip",
            string="Payslip",
            readonly=True,
            copy=False,
            index=True,
            ondelete="set null",
        )
    )

    @api.depends("payslip_id")
    def _compute_is_editable(self):
        base = super()
        base._compute_is_editable()
        for expense in self:
            if expense.payslip_id:
                expense.is_editable = False

    @api.depends("payslip_id.state")
    def _compute_state(self):
        previous = {expense.id: expense.state for expense in self}
        explicit_state = self.env.context.get("payslip_explicit_state")
        super()._compute_state()
        for expense in self:
            slip = expense.payslip_id
            if slip and slip.state in ("validated", "paid"):
                expense.state = "paid" if slip.state == "paid" else "posted"
            elif explicit_state in ("draft", "submitted"):
                expense.state = explicit_state
            elif expense.approval_state == "approved":
                expense.state = "approved"
            elif expense.approval_state == "refused":
                expense.state = "refused"
            elif previous.get(expense.id) in ("approved", "posted"):
                expense.state = previous[expense.id]

    def _get_correct_salary_rule_per_expense(
        self,
        structure,
    ):
        """Pick the product salary rules usable for this expense."""
        self.ensure_one()
        empty_rules = self.env["hr.salary.rule"]
        product = self.product_id
        if not product or not structure:
            return empty_rules
        active_rules = product.salary_rule_ids.filtered(
            lambda rule: rule.active
        )
        structure_rules = active_rules.filtered(
            lambda rule: structure.id in rule.struct_ids.ids
        )
        return structure_rules.filtered(
            lambda rule: rule.account_debit
            and _account_type(rule.account_debit) == "liability_payable"
            and getattr(rule.account_debit, "reconcile", False)
        )

    def _get_payslip_amount(self):
        """Amount reimbursed through the payslip input line."""
        self.ensure_one()
        for field_name in ("total_amount", "total_amount_currency", "total"):
            if field_name in self._fields and self[field_name]:
                return self[field_name]
        quantity = self.quantity if "quantity" in self._fields else 1.0
        price = self.price_unit if "price_unit" in self._fields else 0.0
        return price * (quantity or 1.0)

    def _get_expense_account_move(self):
        """Return the expense's own journal entry, when present."""
        self.ensure_one()
        sheet_field = "expense_sheet_id"
        if sheet_field not in self._fields or not self[sheet_field]:
            return self.env["account.move"].browse()
        sheet = self[sheet_field]
        if "account_move_id" in sheet._fields:
            return sheet.account_move_id
        return self.env["account.move"].browse()

    def _is_payslip_eligible(self):
        """Tell whether this expense belongs on a draft payslip now."""
        self.ensure_one()
        return bool(
            self.payment_mode == "payslip_account"
            and self.refund_in_payslip
            and self.state in ("approved", "posted")
        )

    def _get_matching_draft_payslip(self):
        """Return the first draft payslip matching this expense.

        The payslip must belong to the same employee and company and its
        structure must carry a salary rule mapped to the expense product;
        matches are ordered by period start then id.
        """
        self.ensure_one()
        empty_slip = self.env["hr.payslip"]
        employee = self.employee_id
        product = self.product_id
        if not employee or not product:
            return empty_slip
        active_rules = product.salary_rule_ids.filtered(lambda rule: rule.active)
        if not active_rules:
            return empty_slip
        slips = (
            self.env["hr.payslip"]
            .sudo()
            .search(
                [
                    ("employee_id", "=", employee.id),
                    ("company_id", "=", self.company_id.id),
                    ("state", "=", "draft"),
                ],
                order="date_from asc, id asc",
            )
        )
        for slip in slips:
            if slip.struct_id and self._get_correct_salary_rule_per_expense(
                slip.struct_id
            ):
                return slip
        return empty_slip

    def _sync_with_draft_payslip(self):
        """Link eligible expenses to their matching draft payslip and refresh inputs.

        An expense already linked to a matching draft payslip only gets that
        payslip's inputs refreshed. Validated or paid payslips keep their
        expense untouched. When the expense no longer matches its draft
        payslip, the draft releases the expense and its inputs are refreshed.
        """
        for expense in self:
            slip = expense.payslip_id
            if slip and slip.state in ("validated", "paid"):
                continue
            if expense._is_payslip_eligible():
                if (
                    slip
                    and slip.state == "draft"
                    and slip.company_id == expense.company_id
                    and slip.employee_id == expense.employee_id
                    and slip.struct_id
                    and expense._get_correct_salary_rule_per_expense(slip.struct_id)
                ):
                    slip._update_expense_input_line_ids()
                    continue
                if slip:
                    previous = slip
                    expense.with_context(
                        skip_expense_payslip_sync=True
                    ).sudo().write({"payslip_id": False})
                    previous._update_expense_input_line_ids()
                matching = expense._get_matching_draft_payslip()
                if matching:
                    expense.with_context(
                        skip_expense_payslip_sync=True
                    ).sudo().write({"payslip_id": matching.id})
                    matching._update_expense_input_line_ids()
            elif slip and slip.state == "draft":
                previous = slip
                expense.with_context(
                    skip_expense_payslip_sync=True
                ).sudo().write({"payslip_id": False})
                previous._update_expense_input_line_ids()

    def _report_in_next_payslip(self):
        """Report approved expenses for reimbursement through the next payslip."""
        for expense in self:
            values = {}
            if expense.payment_mode != "payslip_account":
                values["payment_mode"] = "payslip_account"
            if not expense.refund_in_payslip:
                values["refund_in_payslip"] = True
            if values:
                expense.with_context(
                    skip_expense_payslip_sync=True
                ).sudo().write(values)
            expense.message_post(
                body=self.env._(
                    "Expense reported for reimbursement in the next payslip."
                )
            )
            expense._sync_with_draft_payslip()
        return True

    def _refuse_release_draft_payslips(self):
        """Release draft payslips on refusal and clear the refund flag.

        A payslip that was a draft before the refusal releases the expense and
        recomputes its inputs; a validated or paid payslip keeps the link.
        """
        for expense in self:
            slip = expense.payslip_id
            if slip and slip.state == "draft":
                expense.with_context(
                    skip_expense_payslip_sync=True
                ).sudo().write({"payslip_id": False})
                slip._update_expense_input_line_ids()
            if expense.refund_in_payslip:
                expense.with_context(
                    skip_expense_payslip_sync=True
                ).sudo().write({"refund_in_payslip": False})

    def write(self, vals):
        if self.env.context.get("skip_expense_payslip_sync"):
            return super().write(vals)
        trigger = bool(set(vals) & _SYNC_VALID_FIELDS)
        refused_write = (
            vals.get("state") == "refused"
            or vals.get("approval_state") == "refused"
        )
        linked_draft_before = self.mapped("payslip_id").filtered(
            lambda slip: slip.state == "draft"
        )
        explicit_state = vals.get("state")
        write_self = self
        if explicit_state in ("draft", "submitted"):
            write_self = self.with_context(
                payslip_explicit_state=explicit_state
            )
        result = super(HrExpensePayslip, write_self).write(vals)
        if not trigger and not (set(vals) & {"payslip_id"}):
            return result
        if not trigger:
            current = self.mapped("payslip_id")
            (linked_draft_before | current.filtered(
                lambda slip: slip.state == "draft"
            ))._update_expense_input_line_ids()
            return result
        refused = self.filtered(
            lambda expense: expense.state == "refused"
            or expense.approval_state == "refused"
        )
        if refused_write:
            refused |= self
        if refused:
            if vals.get("state") == "refused" and not any(
                expense.approval_state == "refused" for expense in refused
            ):
                refused.with_context(
                    skip_expense_payslip_sync=True
                ).sudo().write({"approval_state": "refused"})
            refused._refuse_release_draft_payslips()
        eligible = self - refused
        if eligible:
            eligible._sync_with_draft_payslip()
        refresh = linked_draft_before | self.mapped("payslip_id").filtered(
            lambda slip: slip.state == "draft"
        )
        if refresh:
            refresh._update_expense_input_line_ids()
        return result

    def _create_move(self):
        """Report payslip-paid expenses instead of creating a receipt move."""
        payslip_expenses = self.filtered(
            lambda expense: expense.payment_mode == "payslip_account"
        )
        if payslip_expenses:
            payslip_expenses._report_in_next_payslip()
        other_expenses = self - payslip_expenses
        move = self.env["account.move"].browse()
        if other_expenses:
            move |= super(HrExpensePayslip, other_expenses)._create_move()
        for expense in payslip_expenses:
            if expense.payslip_id:
                move |= expense.payslip_id.move_id
        return move

    def action_remove_from_payslip(
        self,
    ):
        for expense in self:
            slip = expense.payslip_id
            matching = self.env["hr.payslip.input"]
            if slip:
                matching = slip.input_line_ids.filtered(
                    lambda line, expense_id=expense.id: (
                        line.expense_id.id == expense_id
                    )
                )
            expense.with_context(
                skip_expense_payslip_sync=True
            ).sudo().write(
                {"payslip_id": False, "refund_in_payslip": False}
            )
            if matching:
                matching.unlink()
            elif slip:
                slip._update_expense_input_line_ids()

    def action_open_payslip(
        self,
    ):
        self.ensure_one()
        if not self.payslip_id:
            return
        return {
            "type": "ir.actions.act_window",
            "res_model": "hr.payslip",
            "res_id": self.payslip_id.id,
            "view_mode": "form",
        }

    def action_report_in_next_payslip(self):
        """Flag the selected expenses for reimbursement next payslip."""
        for expense in self:
            expense.write(
                {
                    "payment_mode": "payslip_account",
                    "refund_in_payslip": True,
                }
            )
        return True

    def action_refuse(self):
        if all(expense.state in ("submitted", "approved") for expense in self):
            action = super().action_refuse()
        elif any(
            expense.state not in ("submitted", "approved")
            and not (
                expense.payslip_id
                and expense.payslip_id.state in ("validated", "paid")
            )
            for expense in self
        ):
            return super().action_refuse()
        else:
            self._check_can_refuse()
            action = self.env["ir.actions.act_window"]._for_xml_id(
                "hr_expense.hr_expense_refuse_wizard_action"
            )
            action["context"] = dict(
                ast.literal_eval(action["context"]),
                default_expense_ids=self.ids,
            )
        self._refuse_release_draft_payslips()
        return action

    def _do_refuse(self, reason):
        draft_before = self.filtered(
            lambda expense: expense.payslip_id
            and expense.payslip_id.state == "draft"
        )
        result = super()._do_refuse(reason)
        self._refuse_release_draft_payslips()
        for slip in draft_before.mapped("payslip_id"):
            slip._update_expense_input_line_ids()
        return result
