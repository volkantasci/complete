# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Batch payment grouping, validation, export-file tracking, and PDF reporting."""

import base64

from markupsafe import Markup
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import SQL

_BATCH_STATUS_ITEMS = [("draft", "New"), ("sent", "Sent"), ("reconciled", "Reconciled")]
_BATCH_FLOW_ITEMS = [("inbound", "Inbound"), ("outbound", "Outbound")]
_SEQUENCE_BY_FLOW = {
    "inbound": "account.inbound.batch.payment",
    "outbound": "account.outbound.batch.payment",
}
_INACTIVE_PAY_STATES = frozenset({"canceled", "rejected"})
_CONFIRMED_PAY_STATES = frozenset({"paid", "reconciled"})


def _modal_window(title, model_name, record_id):
    return {
        "name": title,
        "res_model": model_name,
        "res_id": record_id,
        "type": "ir.actions.act_window",
        "view_mode": "form",
        "target": "new",
    }


def _file_download_action(attachment_id):
    return {
        "type": "ir.actions.act_url",
        "url": f"/web/content/{attachment_id}?download=true",
        "target": "self",
    }


def _pack_wizard_rows(items, *, blocking):
    rows = []
    for entry in items:
        payload = {
            "description": entry["title"],
            "help_message": entry.get("help", ""),
            "is_error": blocking,
            "payment_ids": [(6, 0, entry["records"].ids)],
        }
        rows.append((0, 0, payload))
    return rows


_MONEY_TOTAL_OPTS = {"compute": "_compute_currency_and_totals", "store": True}


class CompleteBatchPayment(models.Model):
    _name = "account.batch.payment"
    _description = "Payment Batch"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"

    name = fields.Char("Reference", required=True, copy=False, default="New", tracking=True)
    date = fields.Date(
        "Date",
        required=True,
        copy=False,
        default=lambda s: fields.Date.context_today(s),
        tracking=True,
    )
    state = fields.Selection(
        _BATCH_STATUS_ITEMS,
        "State",
        compute="_compute_state",
        store=True,
        default="draft",
        readonly=True,
        tracking=True,
        copy=False,
    )
    journal_id = fields.Many2one(
        "account.journal",
        "Bank",
        domain=[("type", "=", "bank")],
        required=True,
        check_company=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        "res.company", "Company", related="journal_id.company_id", store=True, readonly=True
    )
    batch_type = fields.Selection(
        _BATCH_FLOW_ITEMS, "Batch Type", required=True, default="inbound", tracking=True
    )
    payment_ids = fields.One2many("account.payment", "batch_payment_id", "Payments", required=True)
    available_payment_method_ids = fields.Many2many(
        "account.payment.method", compute="_compute_available_payment_method_ids"
    )
    payment_method_id = fields.Many2one(
        "account.payment.method",
        "Payment Method",
        compute="_compute_batch_payment_method",
        store=True,
        readonly=False,
        tracking=True,
        help="Shared payment method applied across all bundled items in this batch.",
    )
    payment_method_code = fields.Char(
        related="payment_method_id.code", readonly=True, string="Method Code"
    )
    currency_id = fields.Many2one(
        "res.currency", "Currency", compute="_compute_currency_and_totals", store=True
    )
    company_currency_id = fields.Many2one(
        "res.currency", "Company Currency", related="company_id.currency_id", readonly=True
    )
    amount = fields.Monetary(
        "Amount", compute="_compute_currency_and_totals", store=True, currency_field="currency_id"
    )
    amount_unsigned = fields.Monetary(
        "Unsigned Amount", currency_field="currency_id", **_MONEY_TOTAL_OPTS
    )
    amount_residual = fields.Monetary(
        "Residual Amount",
        compute="_compute_currency_and_totals",
        store=True,
        currency_field="company_currency_id",
    )
    amount_residual_currency = fields.Monetary(
        "Residual Amount (Currency)",
        compute="_compute_currency_and_totals",
        store=True,
        currency_field="currency_id",
    )
    export_file = fields.Binary("Export File", attachment=True, copy=False, readonly=True)
    export_file_attachment_id = fields.Many2one(
        "ir.attachment", "Export Attachment", copy=False, readonly=True, ondelete="set null"
    )
    export_filename = fields.Char("Export Filename", copy=False, readonly=True)
    export_file_create_date = fields.Date("Generated On", copy=False, readonly=True)
    file_generation_enabled = fields.Boolean(
        "File Generation Enabled", compute="_compute_can_generate_file"
    )

    @api.depends("batch_type", "journal_id")
    def _compute_available_payment_method_ids(self):
        for rec in self:
            jnl = rec.journal_id
            if not jnl:
                rec.available_payment_method_ids = False
                continue
            method_lines = (
                jnl.inbound_payment_method_line_ids
                if rec.batch_type == "inbound"
                else jnl.outbound_payment_method_line_ids
            )
            rec.available_payment_method_ids = method_lines.mapped("payment_method_id")

    @api.depends("available_payment_method_ids", "payment_ids.payment_method_id")
    def _compute_batch_payment_method(self) -> None:
        for rec in self:
            chosen = rec.payment_ids.mapped("payment_method_id")
            if chosen:
                rec.payment_method_id = chosen[0]
            elif rec.payment_method_id not in rec.available_payment_method_ids:
                rec.payment_method_id = rec.available_payment_method_ids[:1]

    @api.depends("payment_ids.is_matched", "payment_ids.is_sent", "payment_ids.state")
    def _compute_state(self):
        for rec in self:
            live_items = rec.payment_ids.filtered(
                lambda item: item.state not in _INACTIVE_PAY_STATES
            )
            if not live_items:
                rec.state = "draft"
            elif all(item.is_sent and item.is_matched for item in live_items):
                rec.state = "reconciled"
            elif all(item.is_sent for item in live_items):
                rec.state = "sent"
            else:
                rec.state = "draft"

    def _order_to_sql(self, table, order, reverse=False):
        sql_order = super()._order_to_sql(table, order, reverse)
        if order == self._order and (preferred := self.env.context.get("preferred_batch_ids")):
            direction = "ASC" if reverse else "DESC"
            sql_order = SQL(
                "%(id)s in %(preferred)s %(direction)s, %(base_order)s",
                id=table.id,
                preferred=tuple(map(int, preferred)),
                direction=SQL(direction),
                base_order=sql_order,
            )
        return sql_order

    def _convert_amount(self, amount, src_curr, dst_curr, company, rate_date):
        if dst_curr and src_curr != dst_curr:
            return src_curr._convert(amount, dst_curr, company, rate_date)
        return amount

    @api.depends(
        "batch_type",
        "company_id.currency_id",
        "journal_id.currency_id",
        "payment_ids.amount",
        "payment_ids.currency_id",
        "payment_ids.is_matched",
        "payment_ids.state",
    )
    def _compute_currency_and_totals(self):
        fallback_day = fields.Date.context_today(self)
        for rec in self:
            batch_curr = rec.journal_id.currency_id or rec.company_id.currency_id
            comp_curr = rec.company_id.currency_id
            rec.currency_id = batch_curr
            direction_sign = 1.0 if rec.batch_type == "inbound" else -1.0
            sum_curr = rem_curr = rem_comp = 0.0
            for item in rec.payment_ids.filtered(lambda p: p.state not in _INACTIVE_PAY_STATES):
                conv_day = item.date or rec.date or fallback_day
                amt_batch = self._convert_amount(
                    item.amount, item.currency_id, batch_curr, rec.company_id, conv_day
                )
                sum_curr += amt_batch
                if not item.is_matched:
                    rem_curr += amt_batch
                    rem_comp += self._convert_amount(
                        item.amount, item.currency_id, comp_curr, rec.company_id, conv_day
                    )
            rec.amount_unsigned = sum_curr
            rec.amount = sum_curr * direction_sign
            rec.amount_residual_currency = rem_curr * direction_sign
            rec.amount_residual = rem_comp * direction_sign

    @api.depends("payment_method_code")
    def _compute_can_generate_file(self) -> None:
        supported = frozenset(self._get_methods_generating_files())
        for rec in self:
            rec.file_generation_enabled = bool(rec.payment_method_code in supported)

    def _compute_display_name(self):
        labels = dict(_BATCH_STATUS_ITEMS)
        for rec in self:
            tag = labels.get(rec.state)
            rec.display_name = f"{rec.name} ({tag})" if tag else rec.name

    def _allocate_sequence_ref(self, vals):
        flow = vals.get("batch_type", "inbound")
        code = _SEQUENCE_BY_FLOW.get(flow, "account.outbound.batch.payment")
        jnl = self.env["account.journal"].browse(vals.get("journal_id"))
        owner_id = jnl.company_id.id if jnl else self.env.company.id
        return (
            self.env["ir.sequence"]
            .with_company(owner_id)
            .next_by_code(code, sequence_date=vals.get("date"))
            or "BATCH/NEW"
        )

    @api.model_create_multi
    def create(self, vals_list):
        for entry in vals_list:
            if not entry.get("name") or entry["name"] == "New":
                entry["name"] = self._allocate_sequence_ref(entry)
        created = super().create(vals_list)
        for rec in created:
            rec._post_batch_inclusion_notes(rec.payment_ids)
        return created

    def write(self, vals):
        snapshot = {rec.id: rec.payment_ids for rec in self} if "payment_ids" in vals else {}
        outcome = super().write(vals)
        if snapshot:
            empty = self.env["account.payment"]
            for rec in self:
                newly_linked = rec.payment_ids - snapshot.get(rec.id, empty)
                if newly_linked:
                    rec._post_batch_inclusion_notes(newly_linked)
        return outcome

    def _post_batch_inclusion_notes(self, payments):
        self.ensure_one()
        prefix = _("Included in batch payment")
        link_tpl = Markup(
            "%s <a href='#' data-oe-model='account.batch.payment' data-oe-id='%d'>%s</a>"
        )
        note_html = link_tpl % (prefix, self.id, self.name)
        for item in payments:
            item.message_post(body=note_html)

    def unlink(self):
        for rec in self:
            if rec.export_file and any(item.is_sent for item in rec.payment_ids):
                raise UserError(
                    _(
                        "Batch %(ref)s already has an exported bank file and sent payments, "
                        "so it cannot be deleted.",
                        ref=rec.name,
                    )
                )
        return super().unlink()

    @api.constrains("batch_type", "journal_id", "payment_ids", "payment_method_id")
    def _verify_batch_payment_lines(self) -> None:
        for rec in self:
            for item in rec.payment_ids:
                self._assert_payment_fits_batch(rec, item)

    @staticmethod
    def _assert_payment_fits_batch(rec, item):
        if item.amount == 0:
            raise ValidationError(
                _(
                    "Payment %(name)s has a zero amount and cannot be included in a batch.",
                    name=item.display_name,
                )
            )
        if rec.journal_id and item.journal_id != rec.journal_id:
            raise ValidationError(
                _(
                    "Payment %(name)s uses journal %(pj)s, which does not match "
                    "batch journal %(bj)s.",
                    name=item.display_name,
                    pj=item.journal_id.display_name,
                    bj=rec.journal_id.display_name,
                )
            )
        if rec.batch_type not in set(rec.payment_ids.mapped("payment_type")):
            raise ValidationError(
                _(
                    "Batch type %(btype)s does not match the direction of its selected payments.",
                    btype=rec.batch_type,
                )
            )
        if rec.payment_method_id and item.payment_method_id != rec.payment_method_id:
            raise ValidationError(
                _(
                    "Every payment in batch %(ref)s must share payment method %(pm)s.",
                    ref=rec.name,
                    pm=rec.payment_method_id.display_name,
                )
            )

    @api.model
    def _get_methods_generating_files(self) -> list[str]:
        return []

    def _check_batch_validity(self) -> None:
        self.ensure_one()
        if not self.payment_ids:
            raise UserError(_("Add at least one payment before validating this batch."))
        if self.state != "draft":
            raise UserError(_("Only batches in New status can be validated."))

    def check_payments_for_errors(self) -> list[dict]:
        self.ensure_one()
        checks = [
            (
                self.payment_ids.filtered(lambda p: p.state not in _CONFIRMED_PAY_STATES),
                _("Payments must be confirmed (Paid) before batch validation."),
                _("Confirm or remove draft, cancelled, or rejected payments."),
            ),
            (
                self.payment_ids.filtered("is_matched"),
                _("Some payments are already matched to a bank statement."),
                _("Remove already settled payments from this batch."),
            ),
            (
                self.payment_ids.filtered("is_sent"),
                _("Some payments are already marked as sent."),
                _("Remove previously transmitted payments from this batch."),
            ),
            (
                self.payment_ids.filtered(lambda p: p.amount <= 0),
                _("Zero or negative payment amounts are not permitted in a batch."),
                None,
            ),
        ]
        findings = []
        for subset, headline, guidance in checks:
            if subset:
                row = {"title": headline, "records": subset}
                if guidance:
                    row["help"] = guidance
                findings.append(row)
        return findings

    def check_payments_for_warnings(self) -> list[dict]:
        self.ensure_one()
        return []

    def _generate_export_file(self) -> dict:
        self.ensure_one()
        return {}

    def export_batch_payment(self) -> dict | bool:
        self.ensure_one()
        bundle = self._generate_export_file()
        encoded = bundle.get("file") if bundle else None
        if not encoded:
            return False
        b64_text = encoded.decode("ascii") if isinstance(encoded, bytes) else encoded
        fname = bundle.get("filename") or f"{self.name.replace('/', '_')}.xml"
        mime = bundle.get("mimetype") or "application/xml"
        att_vals = {
            "name": fname,
            "type": "binary",
            "raw": base64.b64decode(b64_text),
            "res_model": self._name,
            "res_id": self.id,
            "mimetype": mime,
        }
        att_rec = self.env["ir.attachment"].create(att_vals)
        self.write(
            {
                "export_file": b64_text,
                "export_filename": fname,
                "export_file_attachment_id": att_rec.id,
                "export_file_create_date": fields.Date.context_today(self),
            }
        )
        self.message_post(
            body=_("Generated bank export file %(fname)s.", fname=fname),
            attachment_ids=[att_rec.id],
        )
        return _file_download_action(att_rec.id)

    def _send_after_validation(self) -> None:
        self.ensure_one()
        bundled = self.payment_ids
        bundled.mark_as_sent()
        if bool(self.file_generation_enabled):
            self.export_batch_payment()

    def validate_batch(self, initiate_payment: bool = False) -> bool | dict:
        self.ensure_one()
        self._check_batch_validity()
        blockers = self.check_payments_for_errors()
        notices = self.check_payments_for_warnings()
        has_notices = bool(notices) and not self.env.context.get("skip_batch_warnings")
        if blockers or has_notices:
            if self.env.context.get("raise_on_batch_error"):
                raise UserError("; ".join(item["title"] for item in blockers))
            if blockers and not self.env.context.get("open_batch_error_wizard"):
                raise UserError("\n".join(f"- {item['title']}" for item in blockers))
            return self._open_error_wizard(blockers, notices)
        self._send_after_validation()
        self.invalidate_recordset(["state"])
        return True

    def validate_batch_button(self) -> bool | dict:
        self.ensure_one()
        return self.with_context(open_batch_error_wizard=True).validate_batch()

    def _open_error_wizard(self, error_items, warning_items):
        rows = _pack_wizard_rows(error_items, blocking=True) + _pack_wizard_rows(
            warning_items, blocking=False
        )
        wiz = self.env["account.batch.error.wizard"].create(
            {"batch_payment_id": self.id, "error_line_ids": rows}
        )
        return _modal_window(_("Batch Validation Check"), "account.batch.error.wizard", wiz.id)

    def print_batch_payment(self) -> dict:
        self.ensure_one()
        report = self.env.ref("account_batch_payment.action_print_batch_payment")
        return report.report_action(self, config=False)

    @staticmethod
    def _encode_bytes(raw_bytes):
        return base64.b64encode(raw_bytes).decode("ascii")
