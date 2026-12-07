# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class AccountPayment(models.Model):
    _inherit = "account.payment"

    batch_payment_id = fields.Many2one(
        comodel_name="account.batch.payment",
        string="Batch Payment",
        ondelete="set null",
        copy=False,
        index="btree_not_null",
    )
    batch_payment_count = fields.Integer(
        compute="_compute_batch_payment_count",
    )

    @api.depends("batch_payment_id.payment_ids")
    def _compute_batch_payment_count(self):
        for pay in self:
            pay.batch_payment_count = (
                len(pay.batch_payment_id.payment_ids) if pay.batch_payment_id else 0
            )

    def write(self, vals):
        if vals.get("batch_payment_id"):
            target_id = vals["batch_payment_id"]
            already = self.filtered(
                lambda p: p.batch_payment_id and p.batch_payment_id.id != target_id
            )
            if already:
                raise ValidationError(
                    _(
                        "Payment(s) %(names)s already belong to another batch payment.",
                        names=", ".join(already.mapped("display_name")),
                    )
                )
        return super().write(vals)

    def button_open_batch_payment(self):
        self.ensure_one()
        if not self.batch_payment_id:
            return False
        return {
            "name": _("Batch Payment"),
            "type": "ir.actions.act_window",
            "res_model": "account.batch.payment",
            "view_mode": "form",
            "res_id": self.batch_payment_id.id,
        }

    def action_open_payment_form(self):
        self.ensure_one()
        return {
            "name": self.display_name,
            "type": "ir.actions.act_window",
            "res_model": "account.payment",
            "view_mode": "form",
            "res_id": self.id,
        }

    def create_batch_payment(self):
        if not self:
            raise UserError(_("Select at least one payment to create a batch."))
        errors = []
        not_paid = self.filtered(lambda p: p.state not in ("paid", "reconciled"))
        if not_paid:
            errors.append(_("All selected payments must be confirmed (Paid)."))
        matched = self.filtered("is_matched")
        if matched:
            errors.append(_("Selected payments must not already be matched on a bank statement."))
        batched = self.filtered("batch_payment_id")
        if batched:
            errors.append(_("Selected payments must not already belong to a batch."))
        sent = self.filtered("is_sent")
        if sent:
            errors.append(_("Selected payments must not already be marked as sent."))
        journals = self.mapped("journal_id")
        if len(journals) != 1 or journals.type != "bank":
            errors.append(_("All selected payments must belong to the same bank journal."))
        p_types = set(self.mapped("payment_type"))
        if len(p_types) != 1:
            errors.append(_("Cannot mix inbound and outbound payments inside one batch."))
        methods = self.mapped("payment_method_id")
        if len(methods) != 1:
            errors.append(_("All selected payments must share the same payment method."))
        if any(p.amount <= 0 for p in self):
            errors.append(_("Zero-amount payments cannot be added to a batch."))
        if errors:
            if self.env.context.get("open_create_batch_error_wizard"):
                wiz = self.env["account.create.batch.error.wizard"].create(
                    {"error_message": "\n".join(f"• {e}" for e in errors)}
                )
                return {
                    "name": _("Cannot Create Batch Payment"),
                    "type": "ir.actions.act_window",
                    "res_model": "account.create.batch.error.wizard",
                    "view_mode": "form",
                    "res_id": wiz.id,
                    "target": "new",
                }
            raise UserError("\n".join(errors))

        batch = self.env["account.batch.payment"].create(
            {
                "journal_id": journals.id,
                "payment_ids": [(4, p.id) for p in self],
                "payment_method_id": methods.id,
                "batch_type": next(iter(p_types)),
            }
        )
        return {
            "name": _("Batch Payment"),
            "type": "ir.actions.act_window",
            "res_model": "account.batch.payment",
            "view_mode": "form",
            "res_id": batch.id,
        }
