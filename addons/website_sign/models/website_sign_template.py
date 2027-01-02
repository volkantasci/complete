# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class WebsiteSignTemplate(models.Model):
    """A published sign template selectable from the public website form."""

    _name = "website.sign.template"
    _description = "Website Signature Request Template"
    _order = "sequence, id"

    name = fields.Char("Name", required=True, translate=True)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    template_id = fields.Many2one(
        "sign.template",
        string="Signature Template",
        ondelete="cascade",
        help="Existing signature template reused for website requests.",
    )
    description = fields.Html("Description", translate=True, sanitize=True)
    website_id = fields.Many2one("website", "Website", ondelete="set null")
    origin = fields.Selection(
        [("website", "Website"), ("template", "Signature Template")],
        string="Document Source",
        default="template",
        required=True,
        help="Website documents create a one-time sign template from the file stored "
        "on the website page; Signature Templates reuse an existing sign template.",
    )
    website_document = fields.Binary(
        "Website Document",
        attachment=True,
        help="PDF document offered for signature on the website.",
    )
    website_document_name = fields.Char("Document File Name")

    @api.constrains("origin", "website_document", "template_id")
    def _check_origin_document(self):
        for rec in self:
            if rec.origin == "website" and not rec.website_document:
                raise ValidationError(
                    _("Upload a website document for the signature request template.")
                )
            if rec.origin == "template" and not rec.template_id:
                raise ValidationError(
                    _("Select the signature template used for the website request.")
                )

    def _website_sign_prepare_request(self, name, email, partner=None):
        """Create the sign.request for a website visitor and return (request, signer item)."""
        self.ensure_one()
        SignTemplate = self.env["sign.template"].sudo()
        sign_template = self.template_id.sudo()
        reference = sign_template.name or self.name
        if self.origin == "website":
            from odoo.addons.sign.models.sign_pdf_utils import as_raw_bytes

            raw_bytes = as_raw_bytes(self.website_document)
            created = SignTemplate.create_from_attachment_data(
                [
                    {
                        "name": self.website_document_name or f"{self.name}.pdf",
                        "datas": raw_bytes,
                    }
                ],
                active=False,
                name=reference,
            )
            sign_template = SignTemplate.browse(created["id"])
            sign_template.create_item_and_role(role_name=name or _("Visitor"))
        role = sign_template.sign_item_role_ids.filtered(lambda r: r.name != "Company")[:1] or (
            sign_template.sign_item_role_ids[:1]
        )
        if not role:
            sign_template.create_item_and_role(role_name=name or _("Visitor"))
            role = sign_template.sign_item_role_ids[-1:]
        if not partner:
            partner = self.env["res.partner"].sudo().create(
                {"name": name, "email": email}
            )
        request = (
            self.env["sign.request"]
            .sudo()
            .with_context(no_sign_mail=True)
            .create(
                {
                    "template_id": sign_template.id,
                    "reference": reference,
                    "subject": _("Please sign %(document)s", document=reference),
                    "request_item_ids": [
                        (
                            0,
                            0,
                            {
                                "partner_id": partner.id,
                                "role_id": role.id,
                                "signer_email": email,
                            },
                        )
                    ],
                }
            )
        )
        request.request_item_ids[0].sudo().write({"signer_email": email})
        return request, request.request_item_ids[0]

    @api.model
    def _seed_website_sign_templates(self):
        """Create a public 'Request a signature' entry with a generated sample document."""
        if self.search([], limit=1):
            return
        from odoo.addons.sign.models.sign_pdf_utils import (
            generate_sample_contract_pdf,
        )

        raw = generate_sample_contract_pdf("Website Signature Request")
        default_role = self.env.ref("sign.sign_item_role_default", raise_if_not_found=False)
        text_type = self.env.ref("sign.sign_item_type_text", raise_if_not_found=False)
        sig_type = self.env.ref("sign.sign_item_type_signature", raise_if_not_found=False)
        signature_field_type = sig_type or text_type
        website = self.env["website"].search([], order="id asc", limit=1)
        if not (default_role and signature_field_type):
            return
        sign_template = self.env["sign.template"].sudo().create(
            {
                "name": "Website Signature Request",
                "active": False,
                "is_one_time_request": True,
            }
        )
        self.env["sign.document"].sudo().create_from_attachment_data(
            {
                "name": "Website-Signature-Request.pdf",
                "datas": base64.b64encode(raw).decode("ascii"),
            },
            sign_template.id,
            sequence=0,
        )
        doc = sign_template.document_ids[:1]
        self.env["sign.item"].sudo().create(
            {
                "document_id": doc.id,
                "type_id": signature_field_type.id,
                "responsible_id": default_role.id,
                "page": 1,
                "posX": 0.3,
                "posY": 0.72,
                "width": 0.25,
                "height": 0.06,
                "name": "Signature",
            }
        )
        self.create(
            {
                "name": "Standard agreement",
                "template_id": sign_template.id,
                "origin": "template",
                "website_id": website.id if website else False,
                "description": "<p>Read and sign the standard agreement online.</p>",
            }
        )
