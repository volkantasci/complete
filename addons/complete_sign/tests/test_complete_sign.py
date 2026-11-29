# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools.binary import BinaryBytes


@tagged("post_install", "-at_install")
class TestCompleteSign(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.role_customer = cls.env.ref("complete_sign.sign_role_customer")
        cls.role_officer = cls.env.ref("complete_sign.sign_role_company")
        cls.partner_a = cls.env["res.partner"].create(
            {"name": "Signer Alice", "email": "alice@example.com"}
        )
        cls.partner_b = cls.env["res.partner"].create(
            {"name": "Signer Bob", "email": "bob@example.com"}
        )
        cls.sample_pdf = BinaryBytes(b"%PDF-1.4\nComplete Sign Sample Contract\n%%EOF\n")

    def test_template_spawn_and_sequential_signing_with_seal(self):
        tmpl = self.env["complete.sign.template"].create(
            {
                "name": "Master Services Agreement",
                "routing_mode": "sequential",
                "validity_days": 10,
                "document_data": self.sample_pdf,
                "document_filename": "msa.pdf",
                "slot_ids": [
                    Command.create(
                        {
                            "sequence": 10,
                            "label": "Customer Signature",
                            "slot_type": "signature",
                            "role_id": self.role_customer.id,
                        }
                    ),
                    Command.create(
                        {
                            "sequence": 20,
                            "label": "Company Counter-Signature",
                            "slot_type": "signature",
                            "role_id": self.role_officer.id,
                        }
                    ),
                ],
            }
        )
        self.assertEqual(len(tmpl.document_sha256), 64)
        action = tmpl.action_spawn_request()
        req = self.env["complete.sign.request"].browse(action["res_id"])
        self.assertEqual(len(req.signer_ids), 2)
        req.signer_ids[0].partner_id = self.partner_a
        req.signer_ids[1].partner_id = self.partner_b
        req.action_send()

        self.assertEqual(req.state, "sent")
        self.assertEqual(req.signer_ids[0].state, "pending")
        self.assertEqual(req.signer_ids[1].state, "waiting")

        # Out-of-order signing blocked in sequential mode
        with self.assertRaises(UserError):
            req.signer_ids[1].action_sign("Bob Early", signer_ip="10.0.0.2")

        # First signer signs -> activates second signer
        req.signer_ids[0].action_sign("Alice Signed", signer_ip="10.0.0.1")
        self.assertEqual(req.signer_ids[0].state, "signed")
        self.assertEqual(req.signer_ids[1].state, "pending")
        self.assertEqual(req.state, "sent")

        # Second signer signs -> completes & seals request
        req.signer_ids[1].action_sign("Bob Signed", signer_ip="10.0.0.2")
        self.assertEqual(req.state, "signed")
        self.assertEqual(req.signed_count, 2)
        self.assertEqual(len(req.certificate_sha256), 64)
        self.assertTrue(req.action_verify_integrity())

        # Audit trail captures full lifecycle
        event_types = req.event_ids.mapped("event_type")
        self.assertEqual(event_types, ["created", "sent", "signed", "signed", "completed"])

        # Tampering with seal fails integrity verification
        req.sudo().write({"certificate_sha256": "0" * 64})
        with self.assertRaises(ValidationError):
            req.action_verify_integrity()

    def test_parallel_decline_and_expiration(self):
        req = self.env["complete.sign.request"].create(
            {
                "subject": "NDA Parallel",
                "routing_mode": "parallel",
                "document_data": self.sample_pdf,
                "document_filename": "nda.pdf",
                "signer_ids": [
                    Command.create({"sequence": 10, "partner_id": self.partner_a.id}),
                    Command.create({"sequence": 20, "partner_id": self.partner_b.id}),
                ],
            }
        )
        req.action_send()
        self.assertEqual(set(req.signer_ids.mapped("state")), {"pending"})
        req.signer_ids[1].action_refuse("Clause 4 needs revision")
        self.assertEqual(req.state, "refused")
        req.action_reset_draft()
        self.assertEqual(req.state, "draft")

        # Test expiration job
        req.expires_on = fields.Date.today() - timedelta(days=1)
        req.action_send()
        expired_count = self.env["complete.sign.request"].action_check_expirations()
        self.assertGreaterEqual(expired_count, 1)
        self.assertEqual(req.state, "expired")
