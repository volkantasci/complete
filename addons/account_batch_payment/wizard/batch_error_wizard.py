# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Transient validation and creation feedback dialogs for batch payments."""

from odoo import api, fields, models


class BatchValidationWizard(models.TransientModel):
    _name = "account.batch.error.wizard"
    _description = "Batch Payment Validation Summary"

    batch_payment_id = fields.Many2one(
        "account.batch.payment", "Batch", required=True, readonly=True
    )
    error_line_ids = fields.One2many(
        "account.batch.error.wizard.line", "wizard_id", "Findings", readonly=True
    )
    has_blocking_errors = fields.Boolean(
        "Has Blocking Errors", compute="_compute_has_blocking_errors"
    )

    @api.depends("error_line_ids.is_error")
    def _compute_has_blocking_errors(self):
        for dlg in self:
            dlg.has_blocking_errors = any(row.is_error for row in dlg.error_line_ids)

    def action_proceed(self):
        self.ensure_one()
        return self.batch_payment_id.with_context(skip_batch_warnings=True).validate_batch()


class BatchValidationWizardLine(models.TransientModel):
    _name = "account.batch.error.wizard.line"
    _description = "Batch Payment Validation Finding"

    wizard_id = fields.Many2one(
        "account.batch.error.wizard", "Summary Dialog", required=True, ondelete="cascade"
    )
    description = fields.Char("Message", required=True)
    help_message = fields.Char("Guidance")
    is_error = fields.Boolean("Blocking Error")
    payment_ids = fields.Many2many("account.payment", string="Affected Payments")


class AccountCreateBatchErrorWizard(models.TransientModel):
    _name = "account.create.batch.error.wizard"
    _description = "Batch Creation Issue Notice"

    error_message = fields.Text("Details", readonly=True)
    payment_ids = fields.Many2many("account.payment", string="Selected Payments")

    def action_create_batch(self):
        self.ensure_one()
        payment_model = self.env["account.payment"]
        valid_states = payment_model._valid_payment_states()
        valid_payments = self.payment_ids.filtered(lambda p: p.state in valid_states)
        if not valid_payments:
            return {
                "type": "ir.actions.act_window",
                "res_model": self._name,
                "res_id": self.id,
                "view_mode": "form",
                "target": "new",
            }
        return valid_payments.create_batch_payment()
