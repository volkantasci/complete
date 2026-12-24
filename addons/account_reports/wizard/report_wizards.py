# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
from datetime import timedelta

from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class MulticurrencyRevaluationWizard(models.TransientModel):
    _name = "account.multicurrency.revaluation.wizard"
    _description = "Post Foreign Currency Revaluation Entry"

    company_id = fields.Many2one(
        "res.company", "Company", required=True, default=lambda s: s.env.company
    )
    journal_id = fields.Many2one(
        "account.journal",
        "Journal",
        required=True,
        domain=[("type", "=", "general")],
        default=lambda s: s._default_revaluation_journal(),
    )
    date = fields.Date("Date", required=True, default=fields.Date.context_today)
    reversal_date = fields.Date(
        "Reversal Date",
        required=True,
        default=lambda s: fields.Date.context_today(s) + timedelta(days=1),
    )
    expense_provision_account_id = fields.Many2one(
        "account.account",
        "Expense Account",
        required=True,
        domain=[
            (
                "account_type",
                "in",
                ("expense", "expense_direct_cost", "expense_depreciation", "expense_other"),
            )
        ],
    )
    income_provision_account_id = fields.Many2one(
        "account.account",
        "Income Account",
        required=True,
        domain=[("account_type", "in", ("income", "income_other"))],
    )
    preview_data = fields.Json("Preview Data")
    preview_summary = fields.Text("Summary", compute="_compute_preview_summary")
    show_warning_move_id = fields.Many2one("account.move", "Existing Revaluation Entry")

    @api.model
    def _default_revaluation_journal(self):
        comp = self.env.company
        if comp.account_revaluation_journal_id:
            return comp.account_revaluation_journal_id
        return self.env["account.journal"].search(
            [("company_id", "=", comp.id), ("type", "=", "general")],
            order="sequence asc, id asc",
            limit=1,
        )

    @api.depends("preview_data")
    def _compute_preview_summary(self) -> None:
        for wiz in self:
            rows = wiz.preview_data or []
            if not rows:
                wiz.preview_summary = self.env._(
                    "No unrealized foreign currency adjustments pending."
                )
            else:
                lines = [
                    f"{r.get('account_label')} ({r.get('currency_name')}): "
                    f"{float(r.get('adjustment') or 0.0):,.2f}"
                    for r in rows
                ]
                wiz.preview_summary = "\n".join(lines)

    def create_entries(self) -> dict:
        wiz = self.ensure_one() or self
        rows = [
            r
            for r in (wiz.preview_data or [])
            if not wiz.company_id.currency_id.is_zero(float(r.get("adjustment") or 0.0))
        ]
        if not rows:
            raise UserError(
                self.env._("There are no non-zero foreign currency adjustments to post.")
            )
        adj_lines, rev_lines = [], []
        for r in rows:
            adj = float(r["adjustment"])
            acc_id = int(r["account_id"])
            label = self.env._(
                "FX revaluation: %s (%s)", r.get("account_label"), r.get("currency_name")
            )
            if adj > 0:
                adj_lines.append(
                    Command.create(
                        {"name": label, "account_id": acc_id, "debit": adj, "credit": 0.0}
                    )
                )
                adj_lines.append(
                    Command.create(
                        {
                            "name": label,
                            "account_id": wiz.income_provision_account_id.id,
                            "debit": 0.0,
                            "credit": adj,
                        }
                    )
                )
                rev_lines.append(
                    Command.create(
                        {
                            "name": f"Reversal: {label}",
                            "account_id": acc_id,
                            "debit": 0.0,
                            "credit": adj,
                        }
                    )
                )
                rev_lines.append(
                    Command.create(
                        {
                            "name": f"Reversal: {label}",
                            "account_id": wiz.income_provision_account_id.id,
                            "debit": adj,
                            "credit": 0.0,
                        }
                    )
                )
            else:
                amt = -adj
                adj_lines.append(
                    Command.create(
                        {"name": label, "account_id": acc_id, "debit": 0.0, "credit": amt}
                    )
                )
                adj_lines.append(
                    Command.create(
                        {
                            "name": label,
                            "account_id": wiz.expense_provision_account_id.id,
                            "debit": amt,
                            "credit": 0.0,
                        }
                    )
                )
                rev_lines.append(
                    Command.create(
                        {
                            "name": f"Reversal: {label}",
                            "account_id": acc_id,
                            "debit": amt,
                            "credit": 0.0,
                        }
                    )
                )
                rev_lines.append(
                    Command.create(
                        {
                            "name": f"Reversal: {label}",
                            "account_id": wiz.expense_provision_account_id.id,
                            "debit": 0.0,
                            "credit": amt,
                        }
                    )
                )
        move_env = self.env["account.move"].with_company(wiz.company_id)
        entry = move_env.create(
            {
                "move_type": "entry",
                "journal_id": wiz.journal_id.id,
                "date": wiz.date,
                "ref": self.env._("Unrealized FX Revaluation (%s)", wiz.date),
                "line_ids": adj_lines,
            }
        )
        entry.action_post()
        reversal = move_env.create(
            {
                "move_type": "entry",
                "journal_id": wiz.journal_id.id,
                "date": wiz.reversal_date,
                "ref": self.env._("Reversal of %s", entry.name),
                "reversed_entry_id": entry.id,
                "line_ids": rev_lines,
            }
        )
        reversal.action_post()
        wiz._assign_unrealized_fx_tag()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Revaluation Entries"),
            "res_model": "account.move",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", [entry.id, reversal.id])],
        }

    def _assign_unrealized_fx_tag(self) -> None:
        tag = self.env["account.account.tag"].search(
            [
                ("name", "=", "Unrealized Foreign Exchange"),
                ("applicability", "=", "accounts"),
            ],
            limit=1,
        )
        if not tag:
            tag = self.env["account.account.tag"].sudo().create(
                {"name": "Unrealized Foreign Exchange", "applicability": "accounts"}
            )
        accounts = self.income_provision_account_id | self.expense_provision_account_id
        if accounts:
            accounts.sudo().write({"tag_ids": [Command.link(tag.id)]})


class ReportSendWizard(models.TransientModel):
    _name = "account.report.send"
    _description = "Send Accounting Report Statements"

    partner_ids = fields.Many2many("res.partner", string="Recipients")
    mode = fields.Selection(
        [("single", "Single"), ("multi", "Batch")], "Mode", compute="_compute_mode"
    )
    enable_download = fields.Boolean("Allow Download", default=True)
    checkbox_download = fields.Boolean("Download", default=True)
    enable_send_mail = fields.Boolean("Allow Email", default=True)
    checkbox_send_mail = fields.Boolean("Send by Email", default=True)
    display_mail_composer = fields.Boolean("Show Composer", compute="_compute_mode")
    warnings = fields.Text("Warnings", compute="_compute_warnings")
    mail_template_id = fields.Many2one("mail.template", "Email Template")
    account_report_id = fields.Many2one("account.report", "Report", required=True)
    report_options = fields.Json("Report Options")
    mail_subject = fields.Char("Subject", default="Account Statement")
    mail_body = fields.Html(
        "Body", default="<p>Please find your current account statement attached.</p>"
    )

    @api.depends("partner_ids")
    def _compute_mode(self) -> None:
        for wiz in self:
            single = len(wiz.partner_ids) <= 1
            wiz.mode = "single" if single else "multi"
            wiz.display_mail_composer = single

    @api.depends("partner_ids.email", "checkbox_send_mail")
    def _compute_warnings(self) -> None:
        for wiz in self:
            if wiz.checkbox_send_mail:
                missing = wiz.partner_ids.filtered(lambda p: not p.email)
                wiz.warnings = (
                    self.env._(
                        "Missing email address for: %s", ", ".join(missing.mapped("display_name"))
                    )
                    if missing
                    else ""
                )
            else:
                wiz.warnings = ""

    def action_send_and_print(self) -> dict:
        wiz = self.ensure_one() or self
        if not wiz.partner_ids:
            raise UserError(self.env._("Select at least one partner."))
        report = wiz.account_report_id
        base_opts = wiz.report_options or report.get_options()
        attachments = self.env["ir.attachment"]
        for partner in wiz.partner_ids:
            p_opts = {**base_opts, "partner_ids": [partner.id]}
            pdf = report.export_to_pdf(p_opts)
            att = self.env["ir.attachment"].create(
                {
                    "name": f"{partner.name.replace('/', '_')}_{pdf['file_name']}",
                    "raw": pdf["file_content"],
                    "mimetype": "application/pdf",
                }
            )
            attachments |= att
            if wiz.checkbox_send_mail and partner.email:
                self.env["mail.mail"].create(
                    {
                        "subject": wiz.mail_subject or report.name,
                        "body_html": wiz.mail_body or f"<p>{report.name}</p>",
                        "email_to": partner.email,
                        "attachment_ids": [Command.set(att.ids)],
                    }
                )
        if wiz.checkbox_download and attachments:
            id_csv = ",".join(str(i) for i in attachments.ids)
            return {
                "type": "ir.actions.act_url",
                "url": f"/account_reports/download_attachments/{id_csv}",
                "target": "self",
            }
        return {"type": "ir.actions.act_window_close"}


class ReportExportWizard(models.TransientModel):
    _name = "account_reports.export.wizard"
    _description = "Accounting Report Multi-Format Export"

    export_format_ids = fields.Many2many(
        "account_reports.export.wizard.format",
        relation="ar_export_wizard_format_rel",
        string="Export to",
        required=True,
    )
    doc_name = fields.Char(string="Documents Name")
    report_model = fields.Char("Report Model", default="account.report")
    report_id = fields.Integer("Report ID")
    report_options = fields.Json("Report Options")

    def _get_attachments_to_save(self) -> list[dict]:
        self.ensure_one()
        rep = self.env[self.report_model or "account.report"].browse(self.report_id).exists()
        if not rep:
            raise UserError(self.env._("Target accounting report was not found."))
        options = (
            self.report_options if isinstance(self.report_options, dict) else rep.get_options()
        )
        return [fmt.get_attachment_vals(rep, options) for fmt in self.export_format_ids]

    def export_report(self) -> dict:
        wiz = self.ensure_one() or self
        rep = self.env[wiz.report_model or "account.report"].browse(wiz.report_id).exists()
        fmt = wiz.export_format_ids[:1]
        if not rep or not fmt:
            raise UserError(self.env._("Choose a report export format."))
        options = wiz.report_options if isinstance(wiz.report_options, dict) else rep.get_options()
        return rep.dispatch_report_action(options, "export_file", fmt.fun_to_call)


class ReportExportWizardFormat(models.TransientModel):
    _name = "account_reports.export.wizard.format"
    _description = "Accounting Report Export Format Option"

    name = fields.Char("Format", required=True)
    fun_to_call = fields.Char("Generator Method", required=True)
    export_wizard_id = fields.Many2one(
        "account_reports.export.wizard", "Export Wizard", ondelete="cascade"
    )

    def get_attachment_vals(self, report, options: dict) -> dict:
        self.ensure_one()
        gen = getattr(report, self.fun_to_call, None)
        if not callable(gen):
            raise UserError(self.env._("Export generator '%s' is unavailable.", self.fun_to_call))
        payload = gen(options)
        raw_bytes = payload.get("file_content") or b""
        if isinstance(raw_bytes, str):
            raw_bytes = raw_bytes.encode("utf-8")
        ext = (payload.get("file_type") or "bin").lower()
        mime_map = {
            "pdf": "application/pdf",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "csv": "text/csv",
            "xml": "application/xml",
        }
        base_name = (self.export_wizard_id.doc_name or report.name or "report").strip()
        filename = f"{base_name}.{ext}" if not base_name.lower().endswith(f".{ext}") else base_name
        return {
            "name": filename,
            "raw": raw_bytes,
            "mimetype": mime_map.get(ext, "application/octet-stream"),
            "type": "binary",
        }


class ReportFileDownloadErrorWizard(models.TransientModel):
    _name = "account.report.file.download.error.wizard"
    _description = "Accounting Report Download Error Details"

    actionable_errors = fields.Json("Errors")
    file_content = fields.Binary("Partial File")
    file_name = fields.Char("Filename")
    has_danger_actionable_errors = fields.Boolean("Blocking Errors Present")
    summary_text = fields.Text("Details", compute="_compute_summary_text")

    @api.depends("actionable_errors")
    def _compute_summary_text(self) -> None:
        for wiz in self:
            errs = wiz.actionable_errors or {}
            wiz.summary_text = "\n".join(
                f"[{v.get('level', 'warning').upper()}] {v.get('message', '')}"
                for v in errs.values()
                if isinstance(v, dict)
            ) or json.dumps(errs)


class ReturnCreationWizard(models.TransientModel):
    _name = "account.return.creation.wizard"
    _description = "Create Accounting Return or Audit Working File"

    company_id = fields.Many2one(
        "res.company", "Company", required=True, default=lambda s: s.env.company
    )
    category = fields.Selection(
        [("account_return", "Accounting Return"), ("audit", "Audit Working File")],
        default="account_return",
        required=True,
    )
    available_return_type_ids = fields.Many2many(
        "account.return.type", compute="_compute_available_types"
    )
    return_type_id = fields.Many2one("account.return.type", "Type", required=True)
    date_from = fields.Date("Start Date", required=True)
    date_to = fields.Date("End Date", required=True)
    cycle_ids = fields.Many2many("account.return.audit.cycle", string="Audit Cycles")
    show_duplicate_warning = fields.Boolean(compute="_compute_warnings")

    @api.depends("category", "company_id")
    def _compute_available_types(self) -> None:
        for wiz in self:
            wiz.available_return_type_ids = self.env["account.return.type"].search(
                [
                    ("category", "=", wiz.category),
                    "|",
                    ("country_id", "=", False),
                    ("country_id", "=", wiz.company_id.country_id.id),
                ]
            )

    @api.depends("return_type_id", "company_id", "date_from", "date_to")
    def _compute_warnings(self) -> None:
        for wiz in self:
            wiz.show_duplicate_warning = bool(
                wiz.return_type_id
                and wiz.date_from
                and wiz.date_to
                and self.env["account.return"].search_count(
                    [
                        ("company_id", "=", wiz.company_id.id),
                        ("type_id", "=", wiz.return_type_id.id),
                        ("date_from", "=", wiz.date_from),
                        ("date_to", "=", wiz.date_to),
                    ]
                )
            )

    def action_create(self) -> dict:
        wiz = self.ensure_one() or self
        label = (
            f"FY {wiz.date_to.year} {wiz.return_type_id.name}"
            if wiz.category == "audit"
            else f"{wiz.return_type_id.name} {wiz.date_to.strftime('%B %Y')}"
        )
        created = self.env["account.return"].create(
            {
                "name": label,
                "type_id": wiz.return_type_id.id,
                "company_id": wiz.company_id.id,
                "date_from": wiz.date_from,
                "date_to": wiz.date_to,
                "date_deadline": wiz.date_to
                + timedelta(days=wiz.company_id.account_return_reminder_day or 7),
                "cycle_ids": [Command.set(wiz.cycle_ids.ids)],
            }
        )
        created.refresh_checks()
        return (
            created.action_open_audit_return()
            if wiz.category == "audit"
            else created.action_open_account_return()
        )


class ReturnSubmissionWizard(models.TransientModel):
    _name = "account.return.submission.wizard"
    _description = "Submit Accounting Return"

    return_id = fields.Many2one("account.return", "Return", required=True)
    instructions = fields.Html(
        "Instructions",
        readonly=True,
        default=(
            "<p>Confirm that the return figures have been filed with the tax authority "
            "portal, then mark the return as Submitted.</p>"
        ),
    )

    def action_confirm_submission(self) -> dict:
        wiz = self.ensure_one() or self
        wiz.return_id.with_context(direct_submit=True).action_submit()
        wiz.return_id.message_post(body=self.env._("Return marked as Submitted."))
        return {"type": "ir.actions.act_window_close"}


class ReturnPaymentWizard(models.TransientModel):
    _name = "account.return.payment.wizard"
    _description = "Record Accounting Return Payment"

    company_id = fields.Many2one(
        "res.company", "Company", required=True, default=lambda s: s.env.company
    )
    partner_id = fields.Many2one("res.partner", "Recipient")
    partner_bank_id = fields.Many2one("res.partner.bank", "Bank Account")
    account_number = fields.Char("Account Number", compute="_compute_account_number", readonly=True)

    @api.depends("partner_bank_id")
    def _compute_account_number(self) -> None:
        for wiz in self:
            bank = wiz.partner_bank_id
            wiz.account_number = bank.display_name if bank else ""

    communication = fields.Char("Payment Reference")
    amount_to_pay = fields.Monetary("Amount to Pay", currency_field="currency_id")
    vat_balance = fields.Monetary("Tax Balance", currency_field="currency_id")
    currency_id = fields.Many2one(related="company_id.currency_id", readonly=True)
    return_id = fields.Many2one("account.return", "Return", required=True)
    qr_code = fields.Html("QR Code", readonly=True)

    def action_mark_paid(self) -> dict:
        wiz = self.ensure_one() or self
        wiz.return_id.with_context(direct_pay=True).action_pay()
        wiz.return_id.message_post(body=self.env._("Return marked as Paid."))
        return {"type": "ir.actions.act_window_close"}


class QrCodePaymentWizard(models.TransientModel):
    _name = "qr.code.payment.wizard"
    _description = "QR Code Payment Display"

    company_id = fields.Many2one("res.company", "Company", default=lambda s: s.env.company)
    partner_id = fields.Many2one("res.partner", "Recipient")
    partner_bank_id = fields.Many2one("res.partner.bank", "Bank Account")
    account_number = fields.Char("Account Number")
    communication = fields.Char("Reference")
    amount_to_pay = fields.Monetary("Amount", currency_field="currency_id")
    vat_balance = fields.Monetary("Balance", currency_field="currency_id")
    currency_id = fields.Many2one(related="company_id.currency_id", readonly=True)
    return_id = fields.Many2one("account.return", "Return")
    qr_code = fields.Html("QR Code", readonly=True)
