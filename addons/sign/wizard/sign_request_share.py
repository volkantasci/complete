# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class SignRequestShare(models.TransientModel):
    _name = "sign.request.share"
    _description = "Share Signature Document Dialog"

    template_id = fields.Many2one("sign.template", required=True, readonly=True)
    sign_request_id = fields.Many2one("sign.request", required=True, readonly=True)
    is_shared = fields.Boolean(related="sign_request_id.is_shared", readonly=True)
    share_link = fields.Char(related="sign_request_id.share_link", readonly=True)
    validity = fields.Date(
        related="sign_request_id.validity",
        string="Valid Until",
        readonly=False,
    )

    @api.constrains("validity")
    def _check_validity_not_past(self):
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.validity and rec.validity < today:
                raise ValidationError(_("Share link expiration date cannot be in the past."))

    def action_copy_and_close(self):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "sign_share_and_close_action",
            "params": {"share_link": self.share_link or ""},
        }

    def action_stop_sharing(self):
        self.ensure_one()
        self.template_id.stop_sharing()
        return {"type": "ir.actions.act_window_close"}

    def action_close_request(self):
        return {"type": "ir.actions.act_window_close"}


class SignTemplatePreview(models.TransientModel):
    _name = "sign.template.preview"
    _description = "Signature Template Sample Preview"

    template_id = fields.Many2one("sign.template", required=True, readonly=True)
    document_id = fields.Many2one("sign.document", readonly=True)
    pdf_data = fields.Binary(string="Preview PDF", readonly=True)


class CertificateWizard(models.TransientModel):
    _name = "certificate.wizard"
    _description = "Upload PKCS#12 Signing Certificate Wizard"

    certificate_name = fields.Char(string="Certificate Name", required=True)
    certificate_data = fields.Binary(string="Certificate File (.p12 / .pfx)", required=True)
    certificate_filename = fields.Char(string="Filename")
    pkcs12_password = fields.Char(string="Certificate Password")

    def action_create_certificate(self):
        self.ensure_one()
        if not self.certificate_data:
            raise UserError(_("Upload a .p12 or .pfx certificate file first."))
        cert = self.env["certificate.certificate"].create(
            {
                "name": self.certificate_name,
                "content": self.certificate_data,
                "pkcs12_password": self.pkcs12_password or False,
                "company_id": self.env.company.id,
            }
        )
        if cert.loading_error:
            raise ValidationError(_("Unable to load the certificate file: %s", cert.loading_error))
        self.env.company.signing_certificate_id = cert.id
        return {"type": "ir.actions.act_window_close"}
