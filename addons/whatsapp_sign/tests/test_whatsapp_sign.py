# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import io
import zipfile

from odoo import Command
from odoo.addons.sign.models.sign_pdf_utils import generate_sample_contract_pdf
from odoo.exceptions import UserError, ValidationError
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestWhatsAppSign(HttpCase):
    def test_whatsapp_sign_lifecycle_zip_fallback_and_certificate(self):
        comp_a = self.env.company
        comp_b = self.env["res.company"].create({"name": "Company B No WA E4"})
        wa_account = self.env["whatsapp.account"].create(
            {
                "name": "Sandbox WA E4",
                "app_uid": "app_uid_e4",
                "app_secret": "app_secret_e4",
                "account_uid": "acct_uid_e4",
                "phone_uid": "phone_uid_e4",
                "token": "sandbox_token_e4",
                "allowed_company_ids": [Command.set([comp_a.id])],
            }
        )
        tpl_req = self.env.ref("whatsapp_sign.sign_request_whatsapp_template")
        tpl_done = self.env.ref("whatsapp_sign.sign_request_completion_whatsapp_template")
        tpl_refuse = self.env.ref("whatsapp_sign.sign_request_refusal_whatsapp_template")
        (tpl_req | tpl_done | tpl_refuse).write(
            {"wa_account_id": wa_account.id, "status": "approved"}
        )
        comp_a.write(
            {
                "sign_whatsapp_enabled": True,
                "sign_send_request_wa_template_id": tpl_req.id,
                "request_completion_wa_template_id": tpl_done.id,
                "request_refusal_wa_template_id": tpl_refuse.id,
            }
        )
        comp_b.write({"sign_whatsapp_enabled": False})

        self.assertTrue(
            self.env["sign.send.request"].with_company(comp_a).new({}).is_whatsapp_feature_enabled
        )
        self.assertFalse(
            self.env["sign.send.request"].with_company(comp_b).new({}).is_whatsapp_feature_enabled
        )

        b64 = base64.b64encode(generate_sample_contract_pdf("NDA WA E4")).decode("ascii")
        created = self.env["sign.template"].create_from_attachment_data(
            [{"name": "NDA WA E4.pdf", "datas": b64}], name="NDA WA E4"
        )
        sign_tpl = self.env["sign.template"].browse(created["id"])
        role = self.env.ref("sign.sign_item_role_default")
        self.env["sign.item"].create(
            {
                "document_id": sign_tpl.document_ids[:1].id,
                "type_id": self.env.ref("sign.sign_item_type_text").id,
                "responsible_id": role.id,
                "page": 1,
                "posX": 0.2,
                "posY": 0.7,
                "width": 0.2,
                "height": 0.05,
                "required": False,
            }
        )

        # Company B blocks send_channel='whatsapp'
        signer_ok = self.env["res.partner"].create(
            {"name": "Samir Patel E4", "email": "samir.e4@example.com", "phone": "+14155551234"}
        )
        signer_nophone = self.env["res.partner"].create(
            {"name": "No Phone E4", "email": "nophone.e4@example.com", "phone": False}
        )
        with self.assertRaises(ValidationError):
            self.env["sign.request"].with_company(comp_b).create(
                {
                    "template_id": sign_tpl.id,
                    "reference": "Blocked WA",
                    "communication_company_id": comp_b.id,
                    "send_channel": "whatsapp",
                    "request_item_ids": [
                        Command.create({"role_id": role.id, "partner_id": signer_ok.id})
                    ],
                }
            )

        # Missing signer phone raises UserError in wizard
        wiz_bad = (
            self.env["sign.send.request"]
            .with_company(comp_a)
            .create(
                {
                    "template_id": sign_tpl.id,
                    "filename": "NDA WA E4.pdf",
                    "signer_ids": [
                        Command.create({"role_id": role.id, "partner_id": signer_nophone.id})
                    ],
                }
            )
        )
        with self.assertRaises(UserError):
            wiz_bad.send_via_whatsapp()

        # Attachments for single + deduplicated ZIP download
        att1 = self.env["ir.attachment"].create(
            {"name": "annex.pdf", "raw": b"%PDF-1.4 one", "mimetype": "application/pdf"}
        )
        wiz_ok = (
            self.env["sign.send.request"]
            .with_company(comp_a)
            .create(
                {
                    "template_id": sign_tpl.id,
                    "filename": "NDA WA E4.pdf",
                    "subject": "NDA Packet.pdf",
                    "attachment_ids": [Command.set([att1.id])],
                    "signer_ids": [
                        Command.create({"role_id": role.id, "partner_id": signer_ok.id})
                    ],
                }
            )
        )
        wiz_ok.send_via_whatsapp()
        req = self.env["sign.request"].search(
            [("reference", "=", "NDA WA E4.pdf")], order="id desc", limit=1
        )
        self.assertEqual(req.send_channel, "whatsapp")
        item = req.request_item_ids[:1]
        self.assertIn("/sign/document/mail/", item.sudo().sign_link)
        self.assertIn("/sign/download/attachments/", item.sudo().attachments_download_link)
        self.assertIn("partner_id.phone", item._wa_get_safe_phone_fields())
        self.assertIn("sign_link", item._get_whatsapp_safe_fields())
        self.assertIn("sign_link", item._get_sudo_access_fields())
        wa_msgs = self.env["whatsapp.message"].search([("wa_template_id", "=", tpl_req.id)])
        self.assertTrue(wa_msgs)

        # Invalid token -> 404; single file streams raw bytes
        resp_404 = self.url_open(f"/sign/download/attachments/{req.id}/invalid-token")
        self.assertEqual(resp_404.status_code, 404)
        resp_single = self.url_open(
            f"/sign/download/attachments/{req.id}/{item.sudo().access_token}"
        )
        self.assertEqual(resp_single.status_code, 200)
        self.assertEqual(resp_single.content, b"%PDF-1.4 one")

        # Duplicate attachment filename -> deduplicated ZIP archive
        att2 = self.env["ir.attachment"].create(
            {"name": "annex.pdf", "raw": b"%PDF-1.4 two", "mimetype": "application/pdf"}
        )
        req.write({"attachment_ids": [Command.link(att2.id)]})
        resp_zip = self.url_open(f"/sign/download/attachments/{req.id}/{item.sudo().access_token}")
        self.assertEqual(resp_zip.status_code, 200)
        self.assertEqual(resp_zip.headers.get("Content-Type"), "application/zip")
        with zipfile.ZipFile(io.BytesIO(resp_zip.content)) as zf:
            self.assertEqual(sorted(zf.namelist()), ["annex (1).pdf", "annex.pdf"])

        # Complete signing sends completion WhatsApp notice
        item._sign({})
        self.assertEqual(req.state, "signed")
        self.assertTrue(self.env["whatsapp.message"].search([("wa_template_id", "=", tpl_done.id)]))

        # Certificate QWeb renders masked phone verification digits
        html = self.env["ir.qweb"]._render("sign.report_certificate_completion", {"docs": req})
        self.assertIn("Phone Verification*", str(html))
        self.assertIn("******1234", str(html))

        # Refusal fallback cleanly routes to email if WhatsApp is later disabled
        req2 = (
            self.env["sign.request"]
            .with_company(comp_a)
            .create(
                {
                    "template_id": sign_tpl.id,
                    "reference": "Refuse WA E4",
                    "communication_company_id": comp_a.id,
                    "send_channel": "whatsapp",
                    "request_item_ids": [
                        Command.create({"role_id": role.id, "partner_id": signer_ok.id})
                    ],
                }
            )
        )
        comp_a.write({"sign_whatsapp_enabled": False})
        refuse_wa_before = self.env["whatsapp.message"].search_count(
            [("wa_template_id", "=", tpl_refuse.id)]
        )
        req2.request_item_ids[:1]._refuse(refusal_reason="Need edits")
        self.assertEqual(req2.refusal_reason, "Need edits")
        self.assertEqual(
            self.env["whatsapp.message"].search_count([("wa_template_id", "=", tpl_refuse.id)]),
            refuse_wa_before,
        )
