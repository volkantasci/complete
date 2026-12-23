# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Payment model link and bulk creation entry point for batch payments."""

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

_ELIGIBLE_STATES = frozenset({"paid", "reconciled"})


def _single_form_action(label, model_name, rec_id, *, modal=False):
    action = {
        "name": label,
        "res_model": model_name,
        "res_id": rec_id,
        "type": "ir.actions.act_window",
        "view_mode": "form",
    }
    if modal:
        action["target"] = "new"
    return action


class AccountPayment(models.Model):
    _inherit = "account.payment"

    batch_payment_id = fields.Many2one(
        "account.batch.payment",
        "Batch Payment",
        ondelete="set null",
        copy=False,
        index="btree_not_null",
    )
    batch_payment_count = fields.Integer(
        compute="_compute_batch_payment_count", string="Batch Size"
    )

    @api.depends("batch_payment_id.payment_ids")
    def _compute_batch_payment_count(self):
        for rec in self:
            rec.batch_payment_count = (
                len(rec.batch_payment_id.payment_ids) if rec.batch_payment_id else 0
            )

    def write(self, vals):
        target_batch = vals.get("batch_payment_id")
        if target_batch:
            conflicts = self.filtered(
                lambda r: r.batch_payment_id and r.batch_payment_id.id != target_batch
            )
            if conflicts:
                joined = ", ".join(conflicts.mapped("display_name"))
                raise ValidationError(
                    _("Payment(s) %(names)s already belong to another batch payment.", names=joined)
                )
        return super().write(vals)

    def button_open_batch_payment(self) -> dict | bool:
        self.ensure_one()
        return (
            _single_form_action(
                _("Batch Payment"), "account.batch.payment", self.batch_payment_id.id
            )
            if self.batch_payment_id
            else False
        )

    def action_open_payment_form(self):
        self.ensure_one()
        return _single_form_action(self.display_name, "account.payment", self.id)

    def _collect_batch_creation_issues(self):
        journals = self.mapped("journal_id")
        rules = [
            (
                bool(
                    self.filtered(
                        lambda r: r.state not in self.env["account.payment"]._valid_payment_states()
                    )
                ),
                _("All selected payments must be confirmed (Paid)."),
            ),
            (
                bool(self.filtered("is_matched")),
                _("Selected payments must not already be matched on a bank statement."),
            ),
            (
                bool(self.filtered("batch_payment_id")),
                _("Selected payments must not already belong to a batch."),
            ),
            (
                bool(self.filtered("is_sent")),
                _("Selected payments must not already be marked as sent."),
            ),
            (
                len(journals) != 1 or journals.type != "bank",
                _("All selected payments must belong to the same bank journal."),
            ),
            (
                len(self.mapped("payment_method_id")) != 1,
                _("All selected payments must share the same payment method."),
            ),
            (
                bool(self.filtered("move_id")) and not all(self.mapped("move_id")),
                _("All selected payments must have the same entry presence."),
            ),
            (
                any(r.amount <= 0 for r in self),
                _("Zero-amount payments cannot be added to a batch."),
            ),
        ]
        return [msg for failed, msg in rules if failed]

    def create_batch_payment(self) -> dict:
        if not self:
            raise UserError(_("Select at least one payment to create a batch."))
        issues = self._collect_batch_creation_issues()
        if issues:
            if self.env.context.get("open_create_batch_error_wizard"):
                notice = self.env["account.create.batch.error.wizard"].create(
                    {
                        "error_message": "\n".join(f"• {txt}" for txt in issues),
                        "payment_ids": [(6, 0, self.ids)],
                    }
                )
                return _single_form_action(
                    _("Cannot Create Batch Payment"),
                    "account.create.batch.error.wizard",
                    notice.id,
                    modal=True,
                )
            raise UserError("\n".join(issues))

        created = self.env["account.batch.payment"].create(
            {
                "journal_id": self[0].journal_id.id,
                "payment_ids": [(6, 0, self.ids)],
                "payment_method_id": self[0].payment_method_id.id,
                "batch_type": self[0].payment_method_id.payment_type or self[0].payment_type,
            }
        )
        return _single_form_action(_("Batch Payment"), "account.batch.payment", created.id)
