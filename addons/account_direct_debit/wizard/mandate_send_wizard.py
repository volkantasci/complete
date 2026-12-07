# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64

from odoo import _, api, fields, models


class AccountMandateSendWizard(models.TransientModel):
    _name = "account.mandate.send.wizard"
    _description = "Send and Print Direct Debit Mandate"
    _inherit = ["mail.composer.mixin"]

    mandate_id = fields.Many2one(
        comodel_name="account.direct.debit.mandate",
        string="Mandate",
        required=True,
        readonly=True,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        related="mandate_id.partner_id",
        readonly=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        compute="_compute_company_id",
        store=True,
        readonly=True,
    )
    checkbox_download = fields.Boolean(
        string="Download",
        default=False,
    )
    checkbox_send_mail = fields.Boolean(
        string="Email",
        default=True,
    )
    template_id = fields.Many2one(
        comodel_name="mail.template",
        string="Email template",
        domain="[('model', '=', 'account.mandate.send.wizard')]",
    )
    recipient_ids = fields.Many2many(
        comodel_name="res.partner",
        string="Recipients",
    )
    author_id = fields.Many2one(
        comodel_name="res.partner",
        string="Author",
        default=lambda self: self.env.user.partner_id,
    )
    alerts = fields.Json(
        compute="_compute_alerts",
    )

    @api.depends("mandate_id.company_id")
    def _compute_company_id(self):
        for wiz in self:
            wiz.company_id = wiz.mandate_id.company_id or self.env.company

    @api.depends("mandate_id")
    def _compute_render_model(self):
        for wiz in self:
            wiz.render_model = "account.mandate.send.wizard"

    @api.depends("template_id", "mandate_id")
    def _compute_subject(self):
        for wiz in self:
            res_id = wiz._origin.id or wiz.id
            if wiz.template_id and isinstance(res_id, int):
                rendered = wiz.template_id._render_field("subject", [res_id], compute_lang=True)
                wiz.subject = rendered.get(res_id) or ""
            elif wiz.mandate_id:
                wiz.subject = _(
                    "%(partner)s Direct Debit Mandate",
                    partner=wiz.partner_id.name or "",
                )
            else:
                wiz.subject = False

    @api.depends("template_id", "mandate_id")
    def _compute_body(self):
        for wiz in self:
            res_id = wiz._origin.id or wiz.id
            if wiz.template_id and isinstance(res_id, int):
                rendered = wiz.template_id._render_field(
                    "body_html",
                    [res_id],
                    compute_lang=True,
                    options={"post_process": True},
                )
                wiz.body = rendered.get(res_id) or ""
            else:
                wiz.body = False

    @api.depends(
        "checkbox_send_mail", "recipient_ids", "recipient_ids.email", "mandate_id.partner_bank_id"
    )
    def _compute_alerts(self):
        for wiz in self:
            alerts = {}
            if wiz.checkbox_send_mail:
                missing_mail = wiz.recipient_ids.filtered(lambda p: not p.email)
                if not wiz.recipient_ids or missing_mail:
                    alerts["missing_email"] = {
                        "level": "warning",
                        "message": _(
                            "One or more selected recipients do not have an email address "
                            "configured."
                        ),
                    }
            bank = wiz.mandate_id.partner_bank_id
            if bank and not bank.with_company(wiz.company_id).allow_out_payment:
                alerts["untrusted_bank"] = {
                    "level": "info",
                    "message": _(
                        "The customer bank account is not yet marked as Trusted. "
                        "Validate the bank account before activating this mandate."
                    ),
                }
            wiz.alerts = alerts or False

    def _generate_mandate_pdf_attachment(self):
        self.ensure_one()
        mandate = self.mandate_id
        report = self.env.ref("account_direct_debit.mandate_form_report")
        pdf_bytes, _ext = report._render_qweb_pdf(report.report_name, res_ids=mandate.ids)
        b64 = base64.b64encode(pdf_bytes).decode("ascii")
        safe_ref = (mandate.name or f"mandate_{mandate.id}").replace("/", "_")
        filename = f"Mandate_{safe_ref}.pdf"
        attachment = self.env["ir.attachment"].create(
            {
                "name": filename,
                "type": "binary",
                "raw": pdf_bytes,
                "res_model": mandate._name,
                "res_id": mandate.id,
                "mimetype": "application/pdf",
            }
        )
        mandate.write(
            {
                "mandate_pdf_file": b64,
                "message_main_attachment_id": attachment.id,
                "is_sent": True,
            }
        )
        return attachment

    def action_send_and_print(self):
        self.ensure_one()
        mandate = self.mandate_id
        mandate._check_customer_details_for_mandate()
        attachment = self._generate_mandate_pdf_attachment()
        if self.checkbox_send_mail:
            mandate.message_post(
                body=self.body or _("Attached is your direct debit mandate form for signature."),
                subject=self.subject or _("Direct Debit Mandate %s", mandate.name),
                partner_ids=self.recipient_ids.ids,
                author_id=self.author_id.id or self.env.user.partner_id.id,
                attachment_ids=[attachment.id],
                message_type="comment",
                subtype_xmlid="mail.mt_comment",
            )
        if self.checkbox_download:
            return {
                "type": "ir.actions.act_url",
                "url": f"/web/content/{attachment.id}?download=true",
                "target": "self",
            }
        return {"type": "ir.actions.act_window_close"}
