# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestCompleteApprovals(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.requester = new_test_user(cls.env, login="apr_req", groups="base.group_user")
        cls.rev1 = new_test_user(cls.env, login="apr_rev1", groups="base.group_user")
        cls.rev2 = new_test_user(cls.env, login="apr_rev2", groups="base.group_user")

    def test_sequential_approval_flow_and_validation(self):
        approval_type = self.env["complete.approval.type"].create(
            {
                "name": "CapEx Equipment",
                "min_approvals": 2,
                "sequential_flow": True,
                "include_manager": False,
                "amount_policy": "required",
                "default_reviewer_ids": [
                    Command.create({"sequence": 10, "user_id": self.rev1.id, "mandatory": True}),
                    Command.create({"sequence": 20, "user_id": self.rev2.id, "mandatory": True}),
                ],
            }
        )
        req = self.env["complete.approval.request"].with_user(self.requester).create(
            {"title": "Buy CNC Probe", "type_id": approval_type.id}
        )
        # Missing required amount
        with self.assertRaises(UserError):
            req.action_submit()

        req.amount = 15000.0
        req.action_submit()
        self.assertEqual(req.decision_state, "submitted")
        self.assertEqual(req.reviewer_ids.mapped("vote"), ["pending", "waiting"])

        # Second reviewer cannot approve before first in sequential mode
        with self.assertRaises(UserError):
            req.with_user(self.rev2).action_approve()

        req.with_user(self.rev1).action_approve(comment="Budget verified")
        self.assertEqual(req.decision_state, "submitted")
        self.assertEqual(req.reviewer_ids.mapped("vote"), ["approved", "pending"])

        req.with_user(self.rev2).action_approve(comment="Approved")
        self.assertEqual(req.decision_state, "approved")
        self.assertEqual(req.approved_count, 2)

    def test_refusal_and_reopen_lifecycle(self):
        approval_type = self.env["complete.approval.type"].create(
            {
                "name": "Travel Request",
                "min_approvals": 1,
                "sequential_flow": False,
                "include_manager": False,
                "default_reviewer_ids": [
                    Command.create({"sequence": 10, "user_id": self.rev1.id, "mandatory": True}),
                    Command.create({"sequence": 20, "user_id": self.rev2.id, "mandatory": False}),
                ],
            }
        )
        req = self.env["complete.approval.request"].with_user(self.requester).create(
            {"title": "Ankara Expo Trip", "type_id": approval_type.id}
        )
        req.action_submit()
        req.with_user(self.rev1).action_refuse(comment="Over quarterly travel cap")
        self.assertEqual(req.decision_state, "refused")
        self.assertEqual(req.reviewer_ids.mapped("vote"), ["refused", "cancelled"])

        req.action_reopen()
        self.assertEqual(req.decision_state, "draft")
        self.assertEqual(req.reviewer_ids.mapped("vote"), ["waiting", "waiting"])
