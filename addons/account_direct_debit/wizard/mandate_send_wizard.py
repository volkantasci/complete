# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Transient dialog that renders, emails, and downloads direct debit mandate PDFs."""

import base64

from odoo import _, api, fields, models


class DirectDebitSendWizard(models.TransientModel):
    _name = "account.mandate.send.wizard"
    _description = "Send and Print Direct Debit Mandate"
    _inherit = ["mail.composer.mixin"]

    mandate_id = fields.Many2one(
        "account.direct.debit.mandate", "Mandate", required=True, readonly=True
    )
    partner_id = fields.Many2one(
        "res.partner", related="mandate_id.partner_id", readonly=True, string="Customer"
    )
    company_id = fields.Many2one(
        "res.company", compute="_compute_company_id", store=True, readonly=True, string="Company"
    )
    checkbox_download = fields.Boolean("Download", default=False)
    checkbox_send_mail = fields.Boolean("Email", default=True)
    template_id = fields.Many2one(
        "mail.template", "Email template", domain=[("model", "=", "account.mandate.send.wizard")]
    )
    recipient_ids = fields.Many2many("res.partner", string="Recipients")
    author_id = fields.Many2one("res.partner", "Author", default=lambda s: s.env.user.partner_id)
    alerts = fields.Json(compute="_compute_alerts", string="Notices")

    @api.depends("mandate_id.company_id")
    def _compute_company_id(self):
        for dlg in self:
            dlg.company_id = dlg.mandate_id.company_id or self.env.company

    @api.depends("mandate_id")
    def _compute_render_model(self):
        for dlg in self:
            dlg.render_model = "account.mandate.send.wizard"

    def _render_template_slot(self, slot_name, *, post_process=False):
        self.ensure_one()
        target_id = self._origin.id or self.id
        if not (self.template_id and isinstance(target_id, int)):
            return None
        extra = {"options": {"post_process": True}} if post_process else {}
        return (
            self.template_id._render_field(slot_name, [target_id], compute_lang=True, **extra).get(
                target_id
            )
            or ""
        )

    @api.depends("mandate_id", "template_id")
    def _compute_subject(self):
        for dlg in self:
            rendered = dlg._render_template_slot("subject")
            if rendered is not None:
                dlg.subject = rendered
            elif dlg.mandate_id:
                dlg.subject = _(
                    "%(partner)s Direct Debit Mandate", partner=dlg.partner_id.name or ""
                )
            else:
                dlg.subject = False

    @api.depends("mandate_id", "template_id")
    def _compute_body(self):
        for dlg in self:
            rendered = dlg._render_template_slot("body_html", post_process=True)
            dlg.body = rendered if rendered is not None else False

    @api.depends(
        "checkbox_send_mail", "mandate_id.partner_bank_id", "recipient_ids.email", "recipient_ids"
    )
    def _compute_alerts(self):
        for dlg in self:
            notices = {}
            if dlg.checkbox_send_mail and (
                not dlg.recipient_ids or any(not p.email for p in dlg.recipient_ids)
            ):
                notices["missing_email"] = {
                    "level": "warning",
                    "message": _(
                        "One or more selected recipients do not have an email address configured."
                    ),
                }
            acct = dlg.mandate_id.partner_bank_id
            if acct and not acct.with_company(dlg.company_id).allow_out_payment:
                notices["untrusted_bank"] = {
                    "level": "info",
                    "message": _(
                        "The customer bank account is not yet marked as Trusted. "
                        "Validate the bank account before activating this mandate."
                    ),
                }
            dlg.alerts = notices or False

    def _generate_mandate_pdf_attachment(self):
        self.ensure_one()
        auth = self.mandate_id
        report_rec = self.env.ref("account_direct_debit.mandate_form_report")
        raw_pdf, _fmt = report_rec._render_qweb_pdf(report_rec.report_name, res_ids=auth.ids)
        token = (auth.name or f"mandate_{auth.id}").replace("/", "_")
        att_rec = self.env["ir.attachment"].create(
            {
                "name": f"Mandate_{token}.pdf",
                "type": "binary",
                "raw": raw_pdf,
                "res_model": auth._name,
                "res_id": auth.id,
                "mimetype": "application/pdf",
            }
        )
        auth.write(
            {
                "mandate_pdf_file": base64.b64encode(raw_pdf).decode("ascii"),
                "message_main_attachment_id": att_rec.id,
                "is_sent": True,
            }
        )
        return att_rec

    def action_send_and_print(self):
        self.ensure_one()
        auth = self.mandate_id
        auth._check_customer_details_for_mandate()
        pdf_att = self._generate_mandate_pdf_attachment()
        if self.checkbox_send_mail:
            targets = self.recipient_ids.ids
            auth.message_post(
                body=self.body or _("Attached is your direct debit mandate form for signature."),
                subject=self.subject or _("Direct Debit Mandate %s", auth.name),
                partner_ids=targets,
                author_id=self.author_id.id or self.env.user.partner_id.id,
                attachment_ids=[pdf_att.id],
                message_type="comment",
                subtype_xmlid="mail.mt_comment",
            )
        if self.checkbox_download:
            return {
                "type": "ir.actions.act_url",
                "url": f"/web/content/{pdf_att.id}?download=true",
                "target": "self",
            }
        return {"type": "ir.actions.act_window_close"}
