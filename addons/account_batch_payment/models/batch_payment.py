# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64

from markupsafe import Markup
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class AccountBatchPayment(models.Model):
    _name = "account.batch.payment"
    _description = "Batch Payment"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"

    name = fields.Char(
        string="Reference",
        required=True,
        copy=False,
        default="New",
        tracking=True,
    )
    date = fields.Date(
        string="Date",
        required=True,
        copy=False,
        default=fields.Date.context_today,
        tracking=True,
    )
    state = fields.Selection(
        selection=[
            ("draft", "New"),
            ("sent", "Sent"),
            ("reconciled", "Reconciled"),
        ],
        string="State",
        compute="_compute_state",
        store=True,
        default="draft",
        tracking=True,
        readonly=True,
        copy=False,
    )
    journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Bank",
        domain="[('type', '=', 'bank')]",
        required=True,
        check_company=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        related="journal_id.company_id",
        store=True,
        readonly=True,
    )
    batch_type = fields.Selection(
        selection=[
            ("inbound", "Inbound"),
            ("outbound", "Outbound"),
        ],
        string="Batch Type",
        required=True,
        default="inbound",
        tracking=True,
    )
    payment_ids = fields.One2many(
        comodel_name="account.payment",
        inverse_name="batch_payment_id",
        string="Payments",
        required=True,
    )
    available_payment_method_ids = fields.Many2many(
        comodel_name="account.payment.method",
        compute="_compute_available_payment_method_ids",
    )
    payment_method_id = fields.Many2one(
        comodel_name="account.payment.method",
        string="Payment Method",
        compute="_compute_payment_method_id",
        store=True,
        readonly=False,
        tracking=True,
        help="Shared payment method applied to every payment bundled inside this batch.",
    )
    payment_method_code = fields.Char(
        related="payment_method_id.code",
        readonly=True,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="Currency",
        compute="_compute_currency_and_totals",
        store=True,
    )
    company_currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="Company Currency",
        related="company_id.currency_id",
        readonly=True,
    )
    amount = fields.Monetary(
        string="Amount",
        currency_field="currency_id",
        compute="_compute_currency_and_totals",
        store=True,
    )
    amount_unsigned = fields.Monetary(
        string="Unsigned Amount",
        currency_field="currency_id",
        compute="_compute_currency_and_totals",
        store=True,
    )
    amount_residual = fields.Monetary(
        string="Residual Amount",
        currency_field="company_currency_id",
        compute="_compute_currency_and_totals",
        store=True,
    )
    amount_residual_currency = fields.Monetary(
        string="Residual Amount (Currency)",
        currency_field="currency_id",
        compute="_compute_currency_and_totals",
        store=True,
    )
    export_file = fields.Binary(
        string="Export File",
        attachment=True,
        copy=False,
        readonly=True,
    )
    export_file_attachment_id = fields.Many2one(
        comodel_name="ir.attachment",
        string="Export Attachment",
        copy=False,
        readonly=True,
        ondelete="set null",
    )
    export_filename = fields.Char(
        string="Export Filename",
        copy=False,
        readonly=True,
    )
    export_file_create_date = fields.Date(
        string="Generated On",
        copy=False,
        readonly=True,
    )
    file_generation_enabled = fields.Boolean(
        string="File Generation Enabled",
        compute="_compute_file_generation_enabled",
    )

    @api.depends("journal_id", "batch_type")
    def _compute_available_payment_method_ids(self):
        for batch in self:
            if not batch.journal_id:
                batch.available_payment_method_ids = False
                continue
            lines = (
                batch.journal_id.inbound_payment_method_line_ids
                if batch.batch_type == "inbound"
                else batch.journal_id.outbound_payment_method_line_ids
            )
            batch.available_payment_method_ids = lines.mapped("payment_method_id")

    @api.depends("payment_ids.payment_method_id", "available_payment_method_ids")
    def _compute_payment_method_id(self):
        for batch in self:
            linked_methods = batch.payment_ids.mapped("payment_method_id")
            if linked_methods:
                batch.payment_method_id = linked_methods[0]
            elif batch.payment_method_id in batch.available_payment_method_ids:
                continue
            else:
                batch.payment_method_id = batch.available_payment_method_ids[:1]

    @api.depends("payment_ids.state", "payment_ids.is_sent", "payment_ids.is_matched")
    def _compute_state(self):
        for batch in self:
            active_payments = batch.payment_ids.filtered(
                lambda p: p.state not in ("canceled", "rejected")
            )
            if not active_payments:
                batch.state = "draft"
            elif all(p.is_sent and p.is_matched for p in active_payments):
                batch.state = "reconciled"
            elif all(p.is_sent for p in active_payments):
                batch.state = "sent"
            else:
                batch.state = "draft"

    @api.depends(
        "journal_id.currency_id",
        "company_id.currency_id",
        "batch_type",
        "payment_ids.amount",
        "payment_ids.currency_id",
        "payment_ids.state",
        "payment_ids.is_matched",
    )
    def _compute_currency_and_totals(self):
        for batch in self:
            target_currency = batch.journal_id.currency_id or batch.company_id.currency_id
            batch.currency_id = target_currency
            active = batch.payment_ids.filtered(lambda p: p.state not in ("canceled", "rejected"))
            sign = 1.0 if batch.batch_type == "inbound" else -1.0
            total_curr = 0.0
            unmatched_curr = 0.0
            unmatched_comp = 0.0
            comp_curr = batch.company_id.currency_id
            for pay in active:
                p_date = pay.date or batch.date or fields.Date.context_today(batch)
                val_curr = (
                    pay.currency_id._convert(pay.amount, target_currency, batch.company_id, p_date)
                    if target_currency and pay.currency_id != target_currency
                    else pay.amount
                )
                total_curr += val_curr
                if not pay.is_matched:
                    unmatched_curr += val_curr
                    val_comp = (
                        pay.currency_id._convert(pay.amount, comp_curr, batch.company_id, p_date)
                        if comp_curr and pay.currency_id != comp_curr
                        else pay.amount
                    )
                    unmatched_comp += val_comp
            batch.amount_unsigned = total_curr
            batch.amount = total_curr * sign
            batch.amount_residual_currency = unmatched_curr * sign
            batch.amount_residual = unmatched_comp * sign

    @api.depends("payment_method_code")
    def _compute_file_generation_enabled(self):
        generating = set(self._get_methods_generating_files())
        for batch in self:
            batch.file_generation_enabled = bool(
                batch.payment_method_code and batch.payment_method_code in generating
            )

    def _compute_display_name(self):
        state_labels = dict(self._fields["state"].selection)
        for batch in self:
            label = state_labels.get(batch.state, "")
            batch.display_name = f"{batch.name} ({label})" if label else batch.name

    @api.model_create_multi
    def create(self, vals_list):
        seq_model = self.env["ir.sequence"]
        for vals in vals_list:
            if not vals.get("name") or vals["name"] == "New":
                b_type = vals.get("batch_type", "inbound")
                seq_code = (
                    "account.inbound.batch.payment"
                    if b_type == "inbound"
                    else "account.outbound.batch.payment"
                )
                journal = self.env["account.journal"].browse(vals.get("journal_id"))
                company_id = journal.company_id.id if journal else self.env.company.id
                vals["name"] = (
                    seq_model.with_company(company_id).next_by_code(
                        seq_code, sequence_date=vals.get("date")
                    )
                    or "BATCH/NEW"
                )
        batches = super().create(vals_list)
        for batch in batches:
            batch._log_added_payments(batch.payment_ids)
        return batches

    def write(self, vals):
        previous_by_batch = {b.id: b.payment_ids for b in self} if "payment_ids" in vals else {}
        res = super().write(vals)
        if "payment_ids" in vals:
            for batch in self:
                added = batch.payment_ids - previous_by_batch.get(
                    batch.id, self.env["account.payment"]
                )
                if added:
                    batch._log_added_payments(added)
        return res

    def _log_added_payments(self, payments):
        self.ensure_one()
        for pay in payments:
            pay.message_post(
                body=Markup(
                    "%s <a href='#' data-oe-model='account.batch.payment' data-oe-id='%d'>%s</a>"
                )
                % (_("Included in batch payment"), self.id, self.name)
            )

    def unlink(self):
        for batch in self:
            if batch.export_file and any(p.is_sent for p in batch.payment_ids):
                raise UserError(
                    _(
                        "Batch %(ref)s already has an exported bank file and sent payments, "
                        "so it cannot be deleted.",
                        ref=batch.name,
                    )
                )
        return super().unlink()

    @api.constrains("journal_id", "batch_type", "payment_method_id", "payment_ids")
    def _check_payments_constrains(self):
        for batch in self:
            for pay in batch.payment_ids:
                if pay.amount == 0:
                    raise ValidationError(
                        _(
                            "Payment %(name)s has a zero amount and cannot be included in a batch.",
                            name=pay.display_name,
                        )
                    )
                if batch.journal_id and pay.journal_id != batch.journal_id:
                    raise ValidationError(
                        _(
                            "Payment %(name)s uses journal %(pj)s, which does not match "
                            "batch journal %(bj)s.",
                            name=pay.display_name,
                            pj=pay.journal_id.display_name,
                            bj=batch.journal_id.display_name,
                        )
                    )
                if pay.payment_type != batch.batch_type:
                    raise ValidationError(
                        _(
                            "Payment %(name)s direction does not match this %(btype)s batch.",
                            name=pay.display_name,
                            btype=batch.batch_type,
                        )
                    )
                if batch.payment_method_id and pay.payment_method_id != batch.payment_method_id:
                    raise ValidationError(
                        _(
                            "Every payment in batch %(ref)s must share payment method %(pm)s.",
                            ref=batch.name,
                            pm=batch.payment_method_id.display_name,
                        )
                    )

    @api.model
    def _get_methods_generating_files(self):
        return []

    def _check_batch_validity(self):
        self.ensure_one()
        if not self.payment_ids:
            raise UserError(_("Add at least one payment before validating this batch."))
        if self.state != "draft":
            raise UserError(_("Only batches in New status can be validated."))

    def check_payments_for_errors(self):
        self.ensure_one()
        entries = []
        not_posted = self.payment_ids.filtered(lambda p: p.state not in ("paid", "reconciled"))
        if not_posted:
            entries.append(
                {
                    "title": _("Payments must be confirmed (Paid) before batch validation."),
                    "records": not_posted,
                    "help": _("Confirm or remove draft, cancelled, or rejected payments."),
                }
            )
        already_matched = self.payment_ids.filtered("is_matched")
        if already_matched:
            entries.append(
                {
                    "title": _("Some payments are already matched to a bank statement."),
                    "records": already_matched,
                    "help": _("Remove already settled payments from this batch."),
                }
            )
        already_sent = self.payment_ids.filtered("is_sent")
        if already_sent:
            entries.append(
                {
                    "title": _("Some payments are already marked as sent."),
                    "records": already_sent,
                    "help": _("Remove previously transmitted payments from this batch."),
                }
            )
        zero_lines = self.payment_ids.filtered(lambda p: p.amount <= 0)
        if zero_lines:
            entries.append(
                {
                    "title": _("Zero or negative payment amounts are not permitted in a batch."),
                    "records": zero_lines,
                }
            )
        return entries

    def check_payments_for_warnings(self):
        self.ensure_one()
        return []

    def _generate_export_file(self):
        self.ensure_one()
        return {}

    def export_batch_payment(self):
        self.ensure_one()
        payload = self._generate_export_file()
        if not payload or not payload.get("file"):
            return False
        raw_b64 = payload["file"]
        if isinstance(raw_b64, bytes):
            raw_b64_str = raw_b64.decode("ascii")
        else:
            raw_b64_str = raw_b64
        filename = payload.get("filename") or f"{self.name.replace('/', '_')}.xml"
        mimetype = payload.get("mimetype") or "application/xml"
        attachment = self.env["ir.attachment"].create(
            {
                "name": filename,
                "type": "binary",
                "raw": base64.b64decode(raw_b64_str),
                "res_model": self._name,
                "res_id": self.id,
                "mimetype": mimetype,
            }
        )
        self.write(
            {
                "export_file": raw_b64_str,
                "export_filename": filename,
                "export_file_attachment_id": attachment.id,
                "export_file_create_date": fields.Date.context_today(self),
            }
        )
        # Attach to chatter so XML preview card and download pill render immediately
        self.message_post(
            body=_("Generated bank export file %(fname)s.", fname=filename),
            attachment_ids=[attachment.id],
        )
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{attachment.id}?download=true",
            "target": "self",
        }

    def _send_after_validation(self):
        self.ensure_one()
        self.payment_ids.mark_as_sent()
        if self.file_generation_enabled:
            self.export_batch_payment()

    def validate_batch(self, initiate_payment=False):
        self.ensure_one()
        self._check_batch_validity()
        error_items = self.check_payments_for_errors()
        warning_items = self.check_payments_for_warnings()
        if error_items or (warning_items and not self.env.context.get("skip_batch_warnings")):
            if self.env.context.get("raise_on_batch_error"):
                titles = "; ".join(item["title"] for item in error_items)
                raise UserError(titles)
            if error_items and not self.env.context.get("open_batch_error_wizard"):
                titles = "\n".join(f"- {item['title']}" for item in error_items)
                raise UserError(titles)
            return self._open_error_wizard(error_items, warning_items)
        self._send_after_validation()
        self.invalidate_recordset(["state"])
        return True

    def validate_batch_button(self):
        self.ensure_one()
        return self.with_context(open_batch_error_wizard=True).validate_batch()

    def _open_error_wizard(self, error_items, warning_items):
        line_vals = []
        for item in error_items:
            line_vals.append(
                (
                    0,
                    0,
                    {
                        "description": item["title"],
                        "help_message": item.get("help", ""),
                        "is_error": True,
                        "payment_ids": [(6, 0, item["records"].ids)],
                    },
                )
            )
        for item in warning_items:
            line_vals.append(
                (
                    0,
                    0,
                    {
                        "description": item["title"],
                        "help_message": item.get("help", ""),
                        "is_error": False,
                        "payment_ids": [(6, 0, item["records"].ids)],
                    },
                )
            )
        wizard = self.env["account.batch.error.wizard"].create(
            {
                "batch_payment_id": self.id,
                "error_line_ids": line_vals,
            }
        )
        return {
            "name": _("Batch Validation Check"),
            "type": "ir.actions.act_window",
            "res_model": "account.batch.error.wizard",
            "view_mode": "form",
            "res_id": wizard.id,
            "target": "new",
        }

    def print_batch_payment(self):
        self.ensure_one()
        return self.env.ref("account_batch_payment.action_print_batch_payment").report_action(
            self, config=False
        )

    @staticmethod
    def _encode_bytes(raw_bytes):
        return base64.b64encode(raw_bytes).decode("ascii")
