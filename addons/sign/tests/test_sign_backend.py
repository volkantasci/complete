# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import datetime
import io
from datetime import timedelta
from unittest import mock

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from odoo import fields
from odoo.addons.sign.models.sign_pdf_utils import (
    as_decoded_binary,
    generate_sample_contract_pdf,
    lock_pdf_acroform,
)
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, tagged
from pypdf import PdfReader, PdfWriter
from pypdf.generic import BooleanObject, NameObject, TextStringObject

# 1x1 transparent PNG data URI for signature/stamp testing
TINY_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
    "+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)
TINY_PNG_DATA_URI = f"data:image/png;base64,{TINY_PNG_B64}"


def _make_encrypted_pdf_b64() -> str:
    raw = generate_sample_contract_pdf("Encrypted")
    reader = PdfReader(io.BytesIO(raw))
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.encrypt("secret123")
    buf = io.BytesIO()
    writer.write(buf)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _make_self_signed_cert_and_key():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Complete Test CA")])
    now = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=30))
        .sign(key, hashes.SHA256())
    )
    cert_pem = cert.public_bytes(serialization.Encoding.PEM)
    key_pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return base64.b64encode(cert_pem).decode("ascii"), base64.b64encode(key_pem).decode("ascii")


@tagged("post_install", "-at_install")
class TestSignBackend(HttpCase):
    """Backend tests for Sign covering Scenarios A9, A10, and core domain invariants."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sample_pdf_bytes = generate_sample_contract_pdf("Master Services Agreement")
        cls.sample_pdf_b64 = base64.b64encode(cls.sample_pdf_bytes).decode("ascii")
        cls.sample_pdf2_bytes = generate_sample_contract_pdf("Schedule B - SLA")
        cls.sample_pdf2_b64 = base64.b64encode(cls.sample_pdf2_bytes).decode("ascii")

        cls.role_customer = cls.env.ref("sign.sign_item_role_default")
        cls.role_company = cls.env.ref("sign.sign_item_role_company")

        cls.type_sig = cls.env.ref("sign.sign_item_type_signature")
        cls.type_init = cls.env.ref("sign.sign_item_type_initial")
        cls.type_name = cls.env.ref("sign.sign_item_type_name")
        cls.type_email = cls.env.ref("sign.sign_item_type_email")
        cls.type_phone = cls.env.ref("sign.sign_item_type_phone")
        cls.type_company = cls.env.ref("sign.sign_item_type_company")
        cls.type_text = cls.env.ref("sign.sign_item_type_text")
        cls.type_textarea = cls.env.ref("sign.sign_item_type_textarea")
        cls.type_checkbox = cls.env.ref("sign.sign_item_type_checkbox")
        cls.type_radio = cls.env.ref("sign.sign_item_type_radio")
        cls.type_selection = cls.env.ref("sign.sign_item_type_selection")
        cls.type_date = cls.env.ref("sign.sign_item_type_date")
        cls.type_strike = cls.env.ref("sign.sign_item_type_strikethrough")
        cls.type_stamp = cls.env.ref("sign.sign_item_type_stamp")

        cls.partner_a = cls.env["res.partner"].create(
            {
                "name": "Alice Signer",
                "email": "alice.signer@example.test",
                "phone": "+1 555-0101",
            }
        )
        cls.partner_b = cls.env["res.partner"].create(
            {
                "name": "Bob Approver",
                "email": "bob.approver@example.test",
                "phone": "+1 555-0202",
            }
        )

    def _create_template_with_all_fields(self, multi_doc=False):
        files = [{"name": "MSA.pdf", "datas": self.sample_pdf_b64}]
        if multi_doc:
            files.append({"name": "SLA.pdf", "datas": self.sample_pdf2_b64})
        created = self.env["sign.template"].create_from_attachment_data(
            files, active=True, name="MSA Template"
        )
        tpl = self.env["sign.template"].browse(created["id"])
        doc1 = tpl.document_ids[0]

        opt_yes = self.env["sign.item.option"].create({"value": "Standard"})
        opt_pro = self.env["sign.item.option"].create({"value": "Premium"})
        rset = self.env["sign.item.radio.set"].create({})

        items_vals = [
            (self.type_name, 0.10, 0.20, 0.25, 0.025, "Name", {}),
            (self.type_email, 0.40, 0.20, 0.25, 0.025, "Email", {}),
            (self.type_phone, 0.10, 0.25, 0.20, 0.025, "Phone", {}),
            (self.type_company, 0.40, 0.25, 0.25, 0.025, "Company", {}),
            (
                self.type_text,
                0.10,
                0.30,
                0.25,
                0.025,
                "Fixed Ref",
                {"constant": True, "name": "REF-99"},
            ),
            (self.type_textarea, 0.10, 0.35, 0.40, 0.060, "Notes", {}),
            (self.type_checkbox, 0.10, 0.44, 0.02, 0.020, "Agree", {}),
            (self.type_radio, 0.16, 0.44, 0.02, 0.020, "Radio A", {"radio_set_id": rset.id}),
            (self.type_radio, 0.21, 0.44, 0.02, 0.020, "Radio B", {"radio_set_id": rset.id}),
            (
                self.type_selection,
                0.30,
                0.44,
                0.20,
                0.025,
                "Tier",
                {"option_ids": [(6, 0, [opt_yes.id, opt_pro.id])]},
            ),
            (self.type_date, 0.55, 0.44, 0.18, 0.025, "Date", {}),
            (self.type_strike, 0.10, 0.50, 0.25, 0.020, "Strike", {}),
            (self.type_stamp, 0.50, 0.52, 0.12, 0.070, "Stamp", {}),
            (self.type_init, 0.10, 0.60, 0.10, 0.040, "Initials", {}),
            (self.type_sig, 0.30, 0.60, 0.28, 0.065, "Signature", {}),
        ]
        created_items = self.env["sign.item"]
        for itype, px, py, w, h, label, extra in items_vals:
            vals = {
                "document_id": doc1.id,
                "type_id": itype.id,
                "responsible_id": self.role_customer.id,
                "page": 1,
                "posX": px,
                "posY": py,
                "width": w,
                "height": h,
                "name": label,
                "required": True,
            }
            vals.update(extra)
            created_items |= self.env["sign.item"].create(vals)
        return tpl, created_items

    def test_a9_pdf_validation_locking_stamping_seal_certificate_and_integrity(self):
        # 1. Corrupt & encrypted PDFs must be rejected
        with self.assertRaises(ValidationError):
            self.env["sign.template"].create_from_attachment_data(
                [{"name": "bad.pdf", "datas": base64.b64encode(b"not a pdf").decode("ascii")}]
            )
        with self.assertRaises(ValidationError):
            self.env["sign.template"].create_from_attachment_data(
                [{"name": "enc.pdf", "datas": _make_encrypted_pdf_b64()}]
            )

        # 2. Configure a company X.509 certificate for cryptographic PAdES sealing
        cert_b64, key_b64 = _make_self_signed_cert_and_key()
        pkey = self.env["certificate.key"].create(
            {"name": "Test Sign Key", "content": key_b64, "company_id": self.env.company.id}
        )
        cert = self.env["certificate.certificate"].create(
            {
                "name": "Test Sign Cert",
                "content": cert_b64,
                "private_key_id": pkey.id,
                "company_id": self.env.company.id,
            }
        )
        self.env.company.signing_certificate_id = cert

        # 3. Create multi-doc template with all 14 field types and send request
        tpl, items = self._create_template_with_all_fields(multi_doc=True)
        self.assertEqual(len(tpl.document_ids), 2)

        req = self.env["sign.request"].create(
            {
                "template_id": tpl.id,
                "reference": "MSA-Complete-001",
                "certificate_reference": False,
                "request_item_ids": [
                    (0, 0, {"role_id": self.role_customer.id, "partner_id": self.partner_a.id})
                ],
            }
        )
        self.assertTrue(tpl.has_sign_requests)

        # 4. Template immutability & deletion guards
        with self.assertRaises(UserError):
            items[0].write({"posX": 0.5})
        with self.assertRaises(UserError):
            tpl.unlink()
        with self.assertRaises(UserError):
            self.role_customer.unlink()

        # 5. Read-only item cannot be modified by signer payload
        readonly_item = items.filtered(lambda i: i.constant)[:1]
        signer = req.request_item_ids[0]
        with self.assertRaises(ValidationError):
            signer.sign({str(readonly_item.id): "TAMPERED"})

        # 6. Complete all non-readonly fields and sign
        values_map = {}
        radio_used = False
        for item in items.filtered(lambda i: not i.constant):
            itype = item.type_id.item_type
            if itype in ("signature", "initial", "stamp"):
                values_map[str(item.id)] = TINY_PNG_DATA_URI
            elif itype == "checkbox":
                values_map[str(item.id)] = "on"
            elif itype == "radio":
                if not radio_used:
                    values_map[str(item.id)] = "on"
                    radio_used = True
                else:
                    values_map[str(item.id)] = "off"
            elif itype == "selection":
                values_map[str(item.id)] = str(item.option_ids[0].id)
            elif itype == "strikethrough":
                values_map[str(item.id)] = "strikethrough"
            elif itype == "textarea":
                values_map[str(item.id)] = "Line one\nLine two"
            else:
                values_map[str(item.id)] = f"Val-{item.name}"

        signer.sign(values_map)

        self.assertEqual(req.state, "signed")
        self.assertEqual(signer.state, "completed")
        self.assertTrue(req.integrity)
        self.assertEqual(len(req.request_document_ids), 2)
        for rdoc in req.request_document_ids:
            raw = as_decoded_binary(rdoc.file)
            self.assertTrue(raw.startswith(b"%PDF-"))
            reader = PdfReader(io.BytesIO(raw))
            self.assertGreaterEqual(len(reader.pages), 1)

        # 7. Signed request cannot be deleted
        with self.assertRaises(UserError):
            req.unlink()

        # 8. Certificate of Completion QWeb HTML + PDF rendering
        html_bytes, html_type = (
            self.env["ir.actions.report"]
            .sudo()
            ._render_qweb_html("sign.action_sign_request_certificate", req.ids)
        )
        self.assertEqual(html_type, "html")
        cert_html = html_bytes.decode("utf-8", errors="ignore")
        self.assertIn("Certificate of Completion", cert_html)
        self.assertIn("MSA-Complete-001", cert_html)
        self.assertIn("Alice Signer", cert_html)

        pdf_bytes, content_type = (
            self.env["ir.actions.report"]
            .sudo()
            .with_context(force_report_rendering=True)
            ._render_qweb_pdf("sign.action_sign_request_certificate", res_ids=req.ids)
        )
        self.assertEqual(content_type, "pdf")
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))

        # 9. Green Savings report values
        gs = self.env["report.sign.green_savings_report"]._get_report_values(docids=None)
        self.assertGreaterEqual(gs["metrics"]["sheets"], 2)
        self.assertGreater(gs["metrics"]["water_l"], 0)

        # 10. Append-only audit log guards & SHA-256 tamper detection
        log = req.sign_log_ids[:1]
        self.assertTrue(log)
        with self.assertRaises(UserError):
            log.write({"ip": "127.0.0.9"})
        with self.assertRaises(UserError):
            log.unlink()

        # Tamper directly in SQL and verify integrity drops to False
        val_rec = req.request_item_ids.mapped("sign_item_value_ids").filtered(
            lambda v: v.value == "Val-Name"
        )[:1]
        self.assertTrue(val_rec)
        self.env.cr.execute(
            "UPDATE sign_request_item_value SET value = 'FORGED' WHERE id = %s",
            (val_rec.id,),
        )
        self.env.invalidate_all()
        self.assertFalse(req.integrity, "Tampering with signed item value must break SHA-256 chain")

    def test_a10_signing_order_auto_write_crons_email_rotation_and_acl(self):
        # 1. Build 2-role template with auto_write linked field on res.partner.function
        created = self.env["sign.template"].create_from_attachment_data(
            [{"name": "OrderAndSync.pdf", "datas": self.sample_pdf_b64}],
            active=True,
            name="Order And Sync",
        )
        tpl = self.env["sign.template"].browse(created["id"])
        doc = tpl.document_ids[0]
        partner_model = self.env["ir.model"]._get("res.partner")
        tpl.model_id = partner_model

        custom_title_type = self.env["sign.item.type"].create(
            {
                "name": "Job Title Sync",
                "item_type": "text",
                "model_id": partner_model.id,
                "auto_field": "function",
                "auto_write": True,
                "shared": True,
            }
        )
        item_r1 = self.env["sign.item"].create(
            {
                "document_id": doc.id,
                "type_id": custom_title_type.id,
                "responsible_id": self.role_customer.id,
                "page": 1,
                "posX": 0.1,
                "posY": 0.2,
                "width": 0.25,
                "height": 0.03,
                "name": "Job Title",
            }
        )
        item_r2 = self.env["sign.item"].create(
            {
                "document_id": doc.id,
                "type_id": self.type_sig.id,
                "responsible_id": self.role_company.id,
                "page": 1,
                "posX": 0.1,
                "posY": 0.4,
                "width": 0.25,
                "height": 0.06,
                "name": "Company Sig",
            }
        )

        # 2. Multi-role Share must raise UserError/ValidationError
        with self.assertRaises((UserError, ValidationError)):
            tpl.open_shared_sign_request()

        # 3. Create via wizard with Signing Order enabled (batch 1 -> batch 2)
        wiz = (
            self.env["sign.send.request"]
            .with_context(
                default_template_id=tpl.id,
                default_reference_doc=f"res.partner,{self.partner_a.id}",
            )
            .create({"set_sign_order": True})
        )
        for line in wiz.signer_ids:
            if line.role_id == self.role_customer:
                line.write({"partner_id": self.partner_a.id, "mail_sent_order": 1})
            else:
                line.write({"partner_id": self.partner_b.id, "mail_sent_order": 2})

        wiz.send_request()
        req = self.env["sign.request"].search([("template_id", "=", tpl.id)], limit=1)
        self.assertEqual(req.state, "sent")

        s1 = req.request_item_ids.filtered(lambda r: r.role_id == self.role_customer)
        s2 = req.request_item_ids.filtered(lambda r: r.role_id == self.role_company)
        self.assertTrue(s1.is_mail_sent, "Batch 1 signer must be invited immediately")
        self.assertFalse(s2.is_mail_sent, "Batch 2 signer must wait until batch 1 signs")

        # Complete batch 1 -> invites batch 2
        s1.sign({str(item_r1.id): "VP Engineering"})
        self.assertEqual(s1.state, "completed")
        self.assertTrue(s2.is_mail_sent, "Batch 2 signer must be invited after batch 1 completes")

        # 4. Partner email change rotates pending signer token and logs update_mail
        old_token = s2.access_token
        self.partner_b.write({"email": "bob.updated@example.test"})
        s2.invalidate_recordset(["access_token", "signer_email"])
        self.assertNotEqual(s2.access_token, old_token)
        self.assertEqual(s2.signer_email, "bob.updated@example.test")
        self.assertTrue(req.sign_log_ids.filtered(lambda entry: entry.action == "update_mail"))

        # 5. Expired HMAC link returns self-service resend page
        expired_url = f"/sign/document/mail/{req.id}/{s2.access_token}?timestamp=1&exp=invalid"
        resp = self.url_open(expired_url)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("expired", resp.text.lower())

        # Complete batch 2 -> request transitions to signed AND auto_write syncs partner_a.function!
        s2.sign({str(item_r2.id): TINY_PNG_DATA_URI})
        self.assertEqual(req.state, "signed")
        self.assertEqual(self.partner_a.function, "VP Engineering")
        self.assertGreaterEqual(self.partner_a.signature_count, 1)

        # 6. Cron tests: scheduled -> sent, and past-validity sent -> expired
        tpl_single_data = self.env["sign.template"].create_from_attachment_data(
            [{"name": "Cron.pdf", "datas": self.sample_pdf_b64}], active=True, name="Cron Template"
        )
        tpl_single = self.env["sign.template"].browse(tpl_single_data["id"])
        self.env["sign.item"].create(
            {
                "document_id": tpl_single.document_ids[0].id,
                "type_id": self.type_name.id,
                "responsible_id": self.role_customer.id,
                "page": 1,
                "posX": 0.1,
                "posY": 0.2,
                "width": 0.2,
                "height": 0.03,
                "name": "Signer Name",
            }
        )
        sched_req = self.env["sign.request"].create(
            {
                "template_id": tpl_single.id,
                "reference": "Scheduled Doc",
                "state": "scheduled",
                "scheduled_date": fields.Datetime.now() - timedelta(minutes=5),
                "request_item_ids": [
                    (0, 0, {"role_id": self.role_customer.id, "partner_id": self.partner_a.id})
                ],
            }
        )
        self.env["sign.request"]._cron_update_state()
        self.assertEqual(sched_req.state, "sent")

        # Past-validity sent request expires via daily reminder cron
        sched_req.write({"validity": fields.Date.today() - timedelta(days=2)})
        self.assertEqual(sched_req.state, "expired")

        exp_req = self.env["sign.request"].create(
            {
                "template_id": tpl_single.id,
                "reference": "Due For Expiry",
                "validity": fields.Date.today() + timedelta(days=5),
                "reminder_enabled": True,
                "reminder": 1,
                "request_item_ids": [
                    (0, 0, {"role_id": self.role_customer.id, "partner_id": self.partner_a.id})
                ],
            }
        )
        self.env.cr.execute(
            "UPDATE sign_request SET validity = %s WHERE id = %s",
            (fields.Date.today() - timedelta(days=1), exp_req.id),
        )
        exp_req.invalidate_recordset(["validity", "state"])
        self.env["sign.request"]._cron_reminder()
        self.assertEqual(exp_req.state, "expired")

        # 7. Access isolation: User: Own Templates cannot edit another user's template or Tags
        sign_user = self.env["res.users"].create(
            {
                "name": "Own Template User",
                "login": "sign_own_user_test",
                "email": "own.user@example.test",
                "group_ids": [(6, 0, [self.env.ref("sign.group_sign_user").id])],
            }
        )
        with self.assertRaises(AccessError):
            tpl.with_user(sign_user).read(["name"])
        with self.assertRaises(AccessError):
            self.env["sign.template.tag"].with_user(sign_user).create({"name": "Forbidden Tag"})

        # Non-blocking auto_write permission fallback: sign_user sends request linked to admin
        # res.users record where sign_user lacks write permission
        own_tpl_data = (
            self.env["sign.template"]
            .with_user(sign_user)
            .create_from_attachment_data(
                [{"name": "Own.pdf", "datas": self.sample_pdf_b64}], active=True, name="Own Tpl"
            )
        )
        own_tpl = self.env["sign.template"].with_user(sign_user).browse(own_tpl_data["id"])
        users_model = self.env["ir.model"]._get("res.users")
        own_tpl.sudo().write({"model_id": users_model.id})
        user_type = (
            self.env["sign.item.type"]
            .sudo()
            .create(
                {
                    "name": "User Login Sync",
                    "item_type": "text",
                    "model_id": users_model.id,
                    "auto_field": "login",
                    "auto_write": True,
                    "shared": True,
                }
            )
        )
        own_item = (
            self.env["sign.item"]
            .with_user(sign_user)
            .create(
                {
                    "document_id": own_tpl.document_ids[0].id,
                    "type_id": user_type.id,
                    "responsible_id": self.role_customer.id,
                    "page": 1,
                    "posX": 0.1,
                    "posY": 0.2,
                    "width": 0.2,
                    "height": 0.03,
                    "name": "Target Login",
                }
            )
        )
        admin_user = self.env.ref("base.user_admin")
        orig_login = admin_user.login
        own_req = (
            self.env["sign.request"]
            .with_user(sign_user)
            .create(
                {
                    "template_id": own_tpl.id,
                    "reference": "Fallback Sync Test",
                    "reference_doc": f"res.users,{admin_user.id}",
                    "request_item_ids": [
                        (0, 0, {"role_id": self.role_customer.id, "partner_id": self.partner_a.id})
                    ],
                }
            )
        )
        # Signing must succeed even though sign_user cannot write admin res.users!
        own_req.request_item_ids[0].sudo().sign({str(own_item.id): "blocked_login"})
        self.assertEqual(own_req.state, "signed")
        self.assertEqual(admin_user.login, orig_login)

    def test_shared_link_refusal_delegation_and_server_action(self):
        created = self.env["sign.template"].create_from_attachment_data(
            [{"name": "NDA.pdf", "datas": self.sample_pdf_b64}], active=True, name="Standard NDA"
        )
        tpl = self.env["sign.template"].browse(created["id"])
        doc = tpl.document_ids[0]
        role_del = self.env["sign.item.role"].create(
            {"name": "Delegateable Role", "change_authorized": True}
        )
        item = self.env["sign.item"].create(
            {
                "document_id": doc.id,
                "type_id": self.type_name.id,
                "responsible_id": role_del.id,
                "page": 1,
                "posX": 0.1,
                "posY": 0.2,
                "width": 0.25,
                "height": 0.03,
                "name": "Full Name",
            }
        )

        # Share link flow
        tpl.open_shared_sign_request()
        shared_req = self.env["sign.request"].search(
            [("template_id", "=", tpl.id), ("state", "=", "shared")], limit=1
        )
        self.assertTrue(shared_req)
        self.assertTrue(tpl.is_sharing)

        # Public signer completes shared link -> spawns child request, keeps shared link reusable
        shared_item = shared_req.request_item_ids[:1]
        resp = self.make_jsonrpc_request(
            f"/sign/send_public/{shared_req.id}/{shared_item.access_token}",
            {"name": "Guest Signer", "mail": "guest.signer@example.test"},
        )
        child_req = self.env["sign.request"].browse(resp["requestID"])
        child_item = child_req.request_item_ids[:1]
        child_item.sign({str(item.id): "Guest Signer"})
        self.assertEqual(child_req.state, "signed")
        self.assertEqual(shared_req.state, "shared")

        # Delegation flow on direct request
        direct_req = self.env["sign.request"].create(
            {
                "template_id": tpl.id,
                "reference": "Delegation NDA",
                "request_item_ids": [
                    (0, 0, {"role_id": role_del.id, "partner_id": self.partner_a.id})
                ],
            }
        )
        s_item = direct_req.request_item_ids[0]
        old_tok = s_item.access_token
        s_item.delegate_signer("Charlie Delegate", "charlie.del@example.test")
        self.assertEqual(s_item.partner_id.email, "charlie.del@example.test")
        self.assertNotEqual(s_item.access_token, old_tok)

        # Refusal flow
        s_item._refuse("Clause 4 unacceptable")
        self.assertEqual(direct_req.state, "canceled")
        self.assertEqual(s_item.state, "canceled")
        self.assertTrue(direct_req.sign_log_ids.filtered(lambda entry: entry.action == "refuse"))

        # Server action Request Signature
        srv_act = self.env["ir.actions.server"].create(
            {
                "name": "Auto Request NDA",
                "model_id": self.env["ir.model"]._get("res.partner").id,
                "state": "sign",
                "sign_template_id": tpl.id,
            }
        )
        before_cnt = self.env["sign.request"].search_count([("template_id", "=", tpl.id)])
        srv_act.with_context(active_model="res.partner", active_id=self.partner_a.id).run()
        after_cnt = self.env["sign.request"].search_count([("template_id", "=", tpl.id)])
        self.assertEqual(after_cnt, before_cnt + 1)


    # ------------------------------------------------------------------ #
    # R16: queued next-batch and completion emails, mail scheduler trigger
    # ------------------------------------------------------------------ #
    def _make_two_batch_template_and_request(self):
        created = self.env["sign.template"].create_from_attachment_data(
            [{"name": "Batches.pdf", "datas": self.sample_pdf_b64}],
            active=True,
            name="Batch Mail Template",
        )
        tpl = self.env["sign.template"].browse(created["id"])
        doc = tpl.document_ids[0]
        item_r1 = self.env["sign.item"].create(
            {
                "document_id": doc.id,
                "type_id": self.type_name.id,
                "responsible_id": self.role_customer.id,
                "page": 1,
                "posX": 0.1,
                "posY": 0.2,
                "width": 0.25,
                "height": 0.03,
                "name": "Customer Name",
            }
        )
        item_r2 = self.env["sign.item"].create(
            {
                "document_id": doc.id,
                "type_id": self.type_name.id,
                "responsible_id": self.role_company.id,
                "page": 1,
                "posX": 0.1,
                "posY": 0.3,
                "width": 0.25,
                "height": 0.03,
                "name": "Company Name",
            }
        )
        wiz = (
            self.env["sign.send.request"]
            .with_context(
                default_template_id=tpl.id,
                default_reference_doc=f"res.partner,{self.partner_a.id}",
            )
            .create({"set_sign_order": True})
        )
        for line in wiz.signer_ids:
            if line.role_id == self.role_customer:
                line.write({"partner_id": self.partner_a.id, "mail_sent_order": 1})
            else:
                line.write({"partner_id": self.partner_b.id, "mail_sent_order": 2})
        wiz.send_request()
        req = self.env["sign.request"].search([("template_id", "=", tpl.id)], limit=1)
        s1 = req.request_item_ids.filtered(lambda r: r.role_id == self.role_customer)
        s2 = req.request_item_ids.filtered(lambda r: r.role_id == self.role_company)
        return req, s1, s2, item_r1, item_r2

    def _outgoing_mails_for(self, email_to):
        return self.env["mail.mail"].sudo().search(
            [("email_to", "ilike", email_to), ("subject", "ilike", "Support")]
        )

    def test_r16_queued_next_batch_and_refusal_when_scheduler_cron_absent(self):
        cron = self.env.ref("mail.ir_cron_mail_scheduler_action")
        req, s1, s2, item_r1, item_r2 = self._make_two_batch_template_and_request()
        self.assertEqual(req.state, "sent")
        self.assertTrue(s1.is_mail_sent)

        # With the mail scheduler cron present, completing batch 1 queues batch 2
        # (no inline send) and triggers the cron.
        triggers_before = self.env["ir.cron.trigger"].sudo().search_count(
            [("cron_id", "=", cron.id)]
        )
        with mock.patch.object(type(self.env["mail.mail"]), "send", autospec=True) as mocked_send:
            s1.sign({str(item_r1.id): "Batch One"})
            self.assertFalse(
                mocked_send.called, "Next-batch invitation must be queued, not sent inline"
            )
        self.assertTrue(s2.is_mail_sent)
        queued = self.env["mail.mail"].sudo().search(
            [
                ("email_to", "ilike", "bob.approver@example.test"),
                ("state", "=", "outgoing"),
            ]
        )
        self.assertTrue(queued, "Next-batch invitation must be queued as outgoing mail")
        triggers_after = self.env["ir.cron.trigger"].sudo().search_count(
            [("cron_id", "=", cron.id)]
        )
        self.assertGreater(
            triggers_after, triggers_before, "Mail scheduler cron must be triggered after queuing"
        )

        # When the scheduler cron record is absent, completion is still processed
        # silently (no crash) and the mails stay queued.
        self.env.cr.execute("DELETE FROM ir_cron WHERE id = %s", (cron.id,))
        self.env.invalidate_all()
        self.assertFalse(
            self.env.ref("mail.ir_cron_mail_scheduler_action", raise_if_not_found=False)
        )
        self.assertFalse(req._trigger_mail_scheduler())
        # Completing with the cron absent is silent (no crash) and leaves mails queued.
        s2.sign({str(item_r2.id): "Batch Two"})
        self.assertEqual(req.state, "signed", "Completion must still proceed without the cron")

    def test_r16_completion_emails_are_queued_and_trigger_scheduler(self):
        req, s1, s2, item_r1, item_r2 = self._make_two_batch_template_and_request()
        cc_partner = self.env["res.partner"].create(
            {"name": "CC Watcher", "email": "cc.watcher@example.test"}
        )
        req.sudo().write({"cc_partner_ids": [(6, 0, [cc_partner.id])]})
        s1.sign({str(item_r1.id): "Batch One"})
        cron = self.env.ref("mail.ir_cron_mail_scheduler_action")
        with mock.patch.object(
            type(self.env["mail.mail"]), "send", autospec=True
        ) as mocked_send, mock.patch.object(
            type(cron), "_trigger", autospec=True
        ) as mocked_trigger:
            s2.sign({str(item_r2.id): "Batch Two"})
            self.assertFalse(
                mocked_send.called,
                "Completion emails must be queued, not sent inline",
            )
            self.assertTrue(
                mocked_trigger.called,
                "Mail scheduler cron must be triggered after completion mails",
            )
        self.assertEqual(req.state, "signed")
        completion_mails = self.env["mail.mail"].sudo().search(
            [
                ("subject", "ilike", "Document Signed"),
                ("state", "=", "outgoing"),
            ]
        )
        self.assertTrue(completion_mails)
        recipients = " ".join(completion_mails.mapped("email_to"))
        self.assertIn("alice.signer@example.test", recipients)
        self.assertIn("bob.approver@example.test", recipients)
        self.assertIn("cc.watcher@example.test", recipients)
        self.assertGreaterEqual(len(completion_mails[0].attachment_ids), 1)

    # ------------------------------------------------------------------ #
    # R17: pooled long sign-item values on the signer page
    # ------------------------------------------------------------------ #
    def test_r17_pooled_long_values_and_inline_short_values(self):
        created = self.env["sign.template"].create_from_attachment_data(
            [{"name": "Pool.pdf", "datas": self.sample_pdf_b64}],
            active=True,
            name="Pooled Template",
        )
        tpl = self.env["sign.template"].browse(created["id"])
        doc = tpl.document_ids[0]
        long_value = "data:image/png;base64," + ("A" * 1500)
        long_frame = "data:image/png;base64," + ("B" * 1500)
        items = self.env["sign.item"]
        for idx in range(3):
            items |= self.env["sign.item"].create(
                {
                    "document_id": doc.id,
                    "type_id": self.type_text.id,
                    "responsible_id": self.role_customer.id,
                    "page": 1,
                    "posX": 0.1,
                    "posY": 0.2 + idx * 0.08,
                    "width": 0.3,
                    "height": 0.05,
                    "name": f"Long {idx}",
                }
            )
        short_item = self.env["sign.item"].create(
            {
                "document_id": doc.id,
                "type_id": self.type_text.id,
                "responsible_id": self.role_customer.id,
                "page": 1,
                "posX": 0.1,
                "posY": 0.6,
                "width": 0.3,
                "height": 0.05,
                "name": "Short",
            }
        )
        req = self.env["sign.request"].create(
            {
                "template_id": tpl.id,
                "reference": "Pooled Request",
                "request_item_ids": [
                    (0, 0, {"role_id": self.role_customer.id, "partner_id": self.partner_a.id})
                ],
            }
        )
        s1 = req.request_item_ids[0]
        all_items = items | short_item
        vals = {
            str(it.id): ("Repeated" if it == short_item else long_value) for it in all_items
        }
        frames = {
            str(it.id): {"frame_value": long_frame, "frame_has_hash": True}
            for it in all_items
        }
        s1.sign(vals, frame_values=frames)

        # The JSON-RPC editor payload pools the long values and keeps short ones inline.
        self.authenticate("admin", "admin")
        payload = self.make_jsonrpc_request(
            f"/sign/get_document/{req.id}/{s1.sudo().access_token}", {}
        )
        self.assertEqual(payload["value_pool"], [long_value, long_frame])
        payload_items = {
            it["id"]: it for d in payload["documents"] for it in d["items"]
        }
        for it in items:
            p = payload_items[it.id]
            self.assertNotIn("value", p)
            self.assertNotIn("frame_value", p)
            self.assertEqual(p["value_ref"], "0")
            self.assertEqual(p["frame_value_ref"], "1")
            self.assertTrue(p["frame_has_hash"])
        short_payload = payload_items[short_item.id]
        self.assertEqual(short_payload["value"], "Repeated")
        self.assertNotIn("value_ref", short_payload)
        # The short item's own frame value is long, so only its frame is pooled.
        self.assertNotIn("frame_value", short_payload)
        self.assertEqual(short_payload["frame_value_ref"], "1")

        # Rendered signer page carries the pool as hidden inputs in pool order.
        self.authenticate(None, None)
        resp = self.url_open(
            f"/sign/document/{req.id}/{s1.sudo().access_token}",
            allow_redirects=False,
        )
        self.assertEqual(resp.status_code, 200)
        html = resp.text
        self.assertEqual(html.count("o_sign_value_pool_input_info"), 2)
        self.assertIn("Repeated", html)
        self.assertEqual(html.count(long_value), 1, "Pool value appears once in hidden input")
        self.assertIn("value_ref", html)

    # ------------------------------------------------------------------ #
    # R18: AcroForm dictionary preserved through template lock and preview
    # ------------------------------------------------------------------ #
    def _make_filled_acroform_pdf(self):
        from reportlab.lib.pagesizes import letter
        from reportlab.pdfgen import canvas as rl_canvas

        buf = io.BytesIO()
        canv = rl_canvas.Canvas(buf, pagesize=letter)
        canv.setFont("Helvetica", 12)
        canv.drawString(64, 720, "Quotation form")
        canv.acroForm.textfield(
            name="quotation_ref",
            value="QUOTE-42",
            x=64,
            y=650,
            width=200,
            height=22,
            fontSize=10,
        )
        canv.save()
        reader = PdfReader(io.BytesIO(buf.getvalue()))
        writer = PdfWriter()
        writer.clone_document_from_reader(reader)
        acroform = writer._root_object["/AcroForm"].get_object()
        acroform[NameObject("/NeedAppearances")] = BooleanObject(True)
        field = acroform["/Fields"][0].get_object()
        if "/AP" in field:
            del field["/AP"]
        field[NameObject("/V")] = TextStringObject("QUOTE-42")
        out = io.BytesIO()
        writer.write(out)
        return out.getvalue()

    def _assert_acroform_preserved(self, pdf_bytes):
        reader = PdfReader(io.BytesIO(pdf_bytes))
        root = reader.trailer["/Root"].get_object()
        self.assertIn("/AcroForm", root, "Output PDF must keep the AcroForm form dictionary")
        acroform = root["/AcroForm"].get_object()
        self.assertTrue(acroform.get("/NeedAppearances"))
        fields = reader.get_fields() or {}
        self.assertIn("quotation_ref", fields)
        self.assertEqual(str(fields["quotation_ref"].get("/V")), "QUOTE-42")
        self.assertTrue(int(fields["quotation_ref"].get("/Ff", 0)) & 1)

    def test_r18_acroform_dictionary_preserved_on_template_and_preview(self):
        source_pdf = self._make_filled_acroform_pdf()
        self._assert_acroform_preserved(lock_pdf_acroform(source_pdf))
        created = self.env["sign.template"].create_from_attachment_data(
            [{"name": "Quotation.pdf", "datas": base64.b64encode(source_pdf).decode("ascii")}],
            active=True,
            name="Quotation Form",
        )
        tpl = self.env["sign.template"].browse(created["id"])
        doc = tpl.document_ids[0]
        doc_bytes = as_decoded_binary(doc.attachment_id.raw)
        self._assert_acroform_preserved(doc_bytes)

        # Add a sign item so the preview renders the overlay over the tricky PDF
        item_type = self.env.ref("sign.sign_item_type_text")
        self.env["sign.item"].create(
            {
                "document_id": doc.id,
                "type_id": item_type.id,
                "responsible_id": self.role_customer.id,
                "page": 1,
                "posX": 0.1,
                "posY": 0.35,
                "width": 0.3,
                "height": 0.05,
                "name": "Preview Note",
            }
        )
        action = tpl.action_template_preview()
        preview = self.env["sign.template.preview"].browse(action["res_id"])
        preview_pdf = as_decoded_binary(preview.pdf_data)
        self._assert_acroform_preserved(preview_pdf)

    # ------------------------------------------------------------------ #
    # R19: linked-record action candidate filtering, redirect document_count
    # ------------------------------------------------------------------ #
    def test_r19_linked_record_action_ignores_active_id_domain_and_redirect_count(self):
        # mail.blacklist is a mail-thread model with no active-id window action of
        # its own once its standard action is removed in this test transaction.
        blacklist = self.env["mail.blacklist"].create({"email": "r19-linked@example.test"})
        actions = self.env["ir.actions.act_window"].sudo().search(
            [("res_model", "=", "mail.blacklist")]
        )
        actions.unlink()
        bad_action = self.env["ir.actions.act_window"].create(
            {
                "name": "Bad active-id action",
                "res_model": "mail.blacklist",
                "view_mode": "list,form",
                "domain": "[('id', '=', active_id)]",
            }
        )
        tpl, _items = self._create_template_with_all_fields()
        request = self.env["sign.request"].create(
            {
                "template_id": tpl.id,
                "reference": "Linked Action Request",
                "reference_doc": f"mail.blacklist,{blacklist.id}",
                "request_item_ids": [
                    (0, 0, {"role_id": self.role_customer.id, "partner_id": self.partner_b.id})
                ],
            }
        )
        resolved = request._get_linked_record_action()
        self.assertEqual(resolved["type"], "ir.actions.act_window")
        self.assertEqual(resolved["res_model"], "mail.blacklist")
        self.assertEqual(resolved["res_id"], blacklist.id)
        self.assertEqual(resolved["view_mode"], "form")
        self.assertEqual(resolved["views"], [(False, "form")])
        self.assertNotIn("id", resolved)
        self.assertNotIn("domain", resolved)

        # A clean candidate window action on the linked record's model is picked and
        # its res_id/views are pinned to the linked record's form.
        good_action = self.env["ir.actions.act_window"].create(
            {
                "name": "Clean blacklist action",
                "res_model": "mail.blacklist",
                "view_mode": "list,form",
                "context": "{'default_active': True}",
            }
        )
        resolved_clean = request._get_linked_record_action()
        self.assertEqual(resolved_clean.get("id"), good_action.id)
        self.assertEqual(resolved_clean["res_id"], blacklist.id)
        self.assertEqual(resolved_clean["view_mode"], "form")
        self.assertEqual(resolved_clean["views"], [(False, "form")])
        self.assertEqual(resolved_clean["context"], "{'default_active': True}")
        bad_action.unlink()
        good_action.unlink()

        # Redirect for a Sign User returning to a signed request includes document_count.
        tpl_two = self.env["sign.template"].create_from_attachment_data(
            [
                {"name": "One.pdf", "datas": self.sample_pdf_b64},
                {"name": "Two.pdf", "datas": self.sample_pdf2_b64},
            ],
            active=True,
            name="Two Document Template",
        )
        self.assertEqual(len(self.env["sign.template"].browse(tpl_two["id"]).document_ids), 2)
        req2 = self.env["sign.request"].create(
            {
                "template_id": tpl_two["id"],
                "reference": "Redirect Count",
                "request_item_ids": [
                    (0, 0, {"role_id": self.role_customer.id, "partner_id": self.partner_a.id})
                ],
            }
        )
        sign_user = self.env["res.users"].create(
            {
                "name": "Sign Redirect User",
                "login": "sign_redirect_user",
                "email": "sign.redirect@example.test",
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("sign.group_sign_user").id,
                        ],
                    )
                ],
            }
        )
        self.authenticate("sign_redirect_user", "sign_redirect_user")
        req2.sudo().write({"state": "signed"})
        resp = self.url_open(
            f"/sign/document/{req2.id}/{req2.sudo().access_token}",
            allow_redirects=False,
        )
        self.assertIn(resp.status_code, (302, 303))
        location = resp.headers.get("Location", "")
        self.assertIn(f"/odoo/sign.request/{req2.id}/action-sign.Document", location)
        self.assertIn("token=", location)
        self.assertIn("document_count=2", location)
        self.assertTrue(sign_user.exists())
