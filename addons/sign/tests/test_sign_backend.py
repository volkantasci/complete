# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import datetime
import io
from datetime import timedelta

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from odoo import fields
from odoo.addons.sign.models.sign_pdf_utils import as_decoded_binary, generate_sample_contract_pdf
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, tagged
from pypdf import PdfReader, PdfWriter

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
