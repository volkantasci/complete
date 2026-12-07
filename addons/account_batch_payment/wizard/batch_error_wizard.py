# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class AccountBatchErrorWizard(models.TransientModel):
    _name = "account.batch.error.wizard"
    _description = "Batch Payment Validation Summary"

    batch_payment_id = fields.Many2one(
        comodel_name="account.batch.payment",
        required=True,
        readonly=True,
    )
    error_line_ids = fields.One2many(
        comodel_name="account.batch.error.wizard.line",
        inverse_name="wizard_id",
        string="Findings",
        readonly=True,
    )
    has_blocking_errors = fields.Boolean(compute="_compute_has_blocking_errors")

    @api.depends("error_line_ids.is_error")
    def _compute_has_blocking_errors(self):
        for wiz in self:
            wiz.has_blocking_errors = any(line.is_error for line in wiz.error_line_ids)

    def action_proceed(self):
        self.ensure_one()
        return self.batch_payment_id.with_context(skip_batch_warnings=True).validate_batch()


class AccountBatchErrorWizardLine(models.TransientModel):
    _name = "account.batch.error.wizard.line"
    _description = "Batch Payment Validation Finding"

    wizard_id = fields.Many2one(
        comodel_name="account.batch.error.wizard",
        required=True,
        ondelete="cascade",
    )
    description = fields.Char(string="Message", required=True)
    help_message = fields.Char(string="Guidance")
    is_error = fields.Boolean(string="Blocking Error")
    payment_ids = fields.Many2many(
        comodel_name="account.payment",
        string="Affected Payments",
    )


class AccountCreateBatchErrorWizard(models.TransientModel):
    _name = "account.create.batch.error.wizard"
    _description = "Batch Creation Issue Notice"

    error_message = fields.Text(string="Details", readonly=True)
