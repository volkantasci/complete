# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, RedirectWarning, UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDirectDebitMandate(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.belgium = cls.env.ref("base.be")
        cls.partner = cls.env["res.partner"].create(
            {
                "name": "DD Customer NV",
                "is_company": True,
                "country_id": cls.belgium.id,
                "email": "dd.customer@example.com",
            }
        )
        cls.partner_bank = cls.env["res.partner.bank"].create(
            {
                "account_number": "BE68539007547034",
                "partner_id": cls.partner.id,
                "allow_out_payment": True,
            }
        )
        cls.basic_user = cls.env["res.users"].create(
            {
                "name": "Basic Accountant",
                "login": "dd_basic_no_trust",
                "email": "dd.basic@example.com",
                "company_id": cls.company.id,
                "company_ids": [(6, 0, [cls.company.id])],
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("account.group_account_basic").id,
                        ],
                    )
                ],
            }
        )

    def test_01_mandate_validation_guards_and_unlink(self):
        today = fields.Date.context_today(self)
        m = self.env["account.direct.debit.mandate"].create(
            {
                "partner_id": self.partner.id,
                "partner_bank_id": self.partner_bank.id,
                "company_id": self.company.id,
                "mandate_type": "generic",
                "start_date": today,
            }
        )
        # Date constraint
        with self.assertRaises(ValidationError):
            m.end_date = today - timedelta(days=1)

        # Missing bank-validation permission denied
        self.basic_user.write(
            {"group_ids": [(3, self.env.ref("account.group_validate_bank_account").id)]}
        )
        with self.assertRaises(AccessError):
            m.with_user(self.basic_user).action_validate_mandate()

        # Missing country raises RedirectWarning
        no_country_partner = self.env["res.partner"].create({"name": "No Country Corp"})
        m_nc = self.env["account.direct.debit.mandate"].create(
            {
                "partner_id": no_country_partner.id,
                "company_id": self.company.id,
                "mandate_type": "generic",
            }
        )
        with self.assertRaises(RedirectWarning):
            m_nc.action_validate_mandate()

        # Untrusted bank raises RedirectWarning
        untrusted = self.env["res.partner.bank"].create(
            {
                "account_number": "FR7630006000011234567890189",
                "partner_id": self.partner.id,
                "allow_out_payment": False,
            }
        )
        m.partner_bank_id = untrusted
        with self.assertRaises(RedirectWarning):
            m.action_validate_mandate()

        # Valid activation + block unlink when non-draft
        m.partner_bank_id = self.partner_bank
        m.action_validate_mandate()
        self.assertEqual(m.state, "active")
        with self.assertRaises(UserError):
            m.unlink()

        # Close sets end_date
        m.action_close_mandate()
        self.assertEqual(m.state, "closed")
        self.assertEqual(m.end_date, today)

        # Draft can be cancelled
        m_nc.action_cancel_mandate()
        self.assertEqual(m_nc.state, "cancelled")

    def test_02_expiry_cron_and_30_day_reminder_dedup(self):
        today = fields.Date.context_today(self)
        m_expired = self.env["account.direct.debit.mandate"].create(
            {
                "partner_id": self.partner.id,
                "partner_bank_id": self.partner_bank.id,
                "company_id": self.company.id,
                "mandate_type": "generic",
                "start_date": today - timedelta(days=90),
                "end_date": today - timedelta(days=2),
            }
        )
        m_expired.action_validate_mandate()

        m_soon = self.env["account.direct.debit.mandate"].create(
            {
                "partner_id": self.partner.id,
                "partner_bank_id": self.partner_bank.id,
                "company_id": self.company.id,
                "mandate_type": "generic",
                "start_date": today - timedelta(days=10),
                "end_date": today + timedelta(days=15),
            }
        )
        m_soon.action_validate_mandate()

        self.env["account.direct.debit.mandate"].cron_update_and_remind_expired_mandates()
        self.assertEqual(m_expired.state, "closed")
        self.assertEqual(m_soon.state, "active")
        self.assertTrue(m_soon.expiration_warning_already_sent)
        msg_count_after_first = len(m_soon.message_ids)

        # Second run does not duplicate reminder
        self.env["account.direct.debit.mandate"].cron_update_and_remind_expired_mandates()
        self.assertEqual(len(m_soon.message_ids), msg_count_after_first)

    def test_03_send_wizard_renders_template_fields(self):
        today = fields.Date.context_today(self)
        mandate = self.env["account.direct.debit.mandate"].create(
            {
                "partner_id": self.partner.id,
                "partner_bank_id": self.partner_bank.id,
                "company_id": self.company.id,
                "mandate_type": "generic",
                "start_date": today,
            }
        )
        act = mandate.action_send_and_print()
        wiz = self.env["account.mandate.send.wizard"].browse(act["res_id"])
        self.assertIn("DD Customer NV", wiz.subject or "")
        self.assertNotIn("{{", wiz.subject or "")
        self.assertIn("DD Customer NV", wiz.body or "")
        self.assertIn(self.company.name, wiz.body or "")
