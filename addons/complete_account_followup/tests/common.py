# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, timedelta

from odoo import Command, fields
from odoo.tests import Form, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class FollowupCommon(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.env.user.company_ids |= cls.company
        cls.env.user.company_id = cls.company
        cls.env.user.group_ids |= cls.env.ref(
            "account_credit_control.group_account_credit_control_manager"
        )
        cls.receivable = cls.company_data["default_account_receivable"]
        cls.policy = cls.env.ref("account_credit_control.credit_control_3_time")
        cls.no_follow_policy = cls.env.ref(
            "account_credit_control.credit_control_no_follow"
        )
        cls.policy.write(
            {
                "account_ids": [Command.set(cls.receivable.ids)],
                "company_id": cls.company.id,
            }
        )
        cls.company.credit_policy_id = cls.policy
        cls.company.followup_auto_reminder = True
        today = fields.Date.context_today(cls.env["res.partner"])
        cls.today = today
        cls.partner = cls.env["res.partner"].create(
            {
                "name": "Follow-up Customer",
                "email": "customer@example.com",
                "property_account_receivable_id": cls.receivable.id,
            }
        )
        cls.partner_no_follow = cls.env["res.partner"].create(
            {
                "name": "No Follow Customer",
                "email": "nofollow@example.com",
                "credit_policy_id": cls.no_follow_policy.id,
                "property_account_receivable_id": cls.receivable.id,
            }
        )
        cls.today = today

    def _invoice(self, partner, amount=100, due_days_ago=10, invoice_date=None, post=True):
        today = fields.Date.context_today(self.env.user)
        invoice_date = invoice_date or (today - timedelta(days=due_days_ago + 5))
        due = today - timedelta(days=due_days_ago)
        move = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": partner.id,
                "invoice_date": invoice_date,
                "invoice_date_due": due,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Service",
                            "quantity": 1,
                            "price_unit": amount,
                            "account_id": self.company_data["default_account_revenue"].id,
                            "tax_ids": [Command.clear()],
                        }
                    )
                ],
            }
        )
        if post:
            move.action_post()
        return move

    def _payment(self, partner, amount):
        return self.env["account.payment"].create(
            {
                "payment_type": "inbound",
                "partner_type": "customer",
                "partner_id": partner.id,
                "amount": amount,
                "journal_id": self.company_data["default_journal_bank"].id,
            }
        )
