# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import fields
from odoo.addons.voip.models.res_partner import encode_t9_name
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestVoipSearchAndActivities(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner_zoe = cls.env["res.partner"].create(
            {
                "name": "Zoë Faßbender",
                "phone": "+49 30 555 0144",
                "email": "zoe.fassbender@example.de",
            }
        )
        cls.partner_camille = cls.env["res.partner"].create(
            {
                "name": "Camille Dupont",
                "phone": "+33 1 55 50 12 34",
                "email": "camille@example.fr",
            }
        )
        cls.partner_nophone = cls.env["res.partner"].create(
            {
                "name": "No Phone Person",
                "email": "nophone@example.com",
            }
        )

    def test_t9_encoding_accents_and_ligatures(self):
        """A3/R1: ITU E.161 encoding handles accents, ligatures, punctuation, and leading space."""
        self.assertEqual(encode_t9_name("Zoë Faßbender"), " 963 3277236337")
        self.assertEqual(encode_t9_name("Camille"), " 2264553")
        self.assertEqual(encode_t9_name("Æon-Œuvre"), " 2366x638873")
        self.assertEqual(self.partner_zoe.t9_name, " 963 3277236337")

    def test_contact_search_t9_prioritization_and_exclusion(self):
        """A3/R2: get_contacts matches T9, skips phone-less partners, prioritizes recent calls."""
        Partner = self.env["res.partner"]
        # T9 '963' matches 'Zoë'
        res_t9 = Partner.get_contacts(search_terms="963")
        ids_t9 = [c["id"] for c in res_t9["contacts"]]
        self.assertIn(self.partner_zoe.id, ids_t9)
        self.assertNotIn(self.partner_nophone.id, ids_t9)

        # T9 '226' matches 'Camille'
        res_cam = Partner.get_contacts(search_terms="226")
        ids_cam = [c["id"] for c in res_cam["contacts"]]
        self.assertIn(self.partner_camille.id, ids_cam)

        # Recent call prioritization boosts Zoë above alphabetically earlier contacts
        self.env["voip.call"].create(
            {
                "phone_number": self.partner_zoe.phone,
                "direction": "outgoing",
                "state": "terminated",
                "duration": 20,
                "partner_id": self.partner_zoe.id,
                "user_id": self.env.uid,
            }
        )
        res_all = Partner.get_contacts(search_terms="", limit=10, prioritized_contacts_limit=3)
        self.assertEqual(res_all["contacts"][0]["id"], self.partner_zoe.id)

        # Active form prefill
        prefill = self.env["voip.call"].get_prefill_data("res.partner", self.partner_camille.id)
        self.assertEqual(prefill["phone_number"], "+33 1 55 50 12 34")
        self.assertEqual(prefill["partner_id"], self.partner_camille.id)

    def test_today_call_activities_queue_and_mixin(self):
        """A4/R8: Activities queue includes overdue & today phonecall activities with phone only."""
        today = fields.Date.context_today(self.env.user)
        yesterday = today - timedelta(days=1)
        tomorrow = today + timedelta(days=1)

        call_type = self.env["voip.activity.mixin"]._voip_ensure_phonecall_activity_type()
        todo_type = self.env.ref("mail.mail_activity_data_todo")

        act_overdue = self.partner_zoe.create_call_in_queue(
            summary="Follow up contract", date_deadline=yesterday
        )
        act_today = self.partner_camille.create_call_in_queue(
            summary="Confirm delivery", date_deadline=today
        )
        act_future = self.partner_camille.create_call_in_queue(
            summary="Next week check-in", date_deadline=tomorrow
        )
        act_todo = self.partner_camille.activity_schedule(
            activity_type_id=todo_type.id,
            summary="Send brochure",
            date_deadline=today,
            user_id=self.env.uid,
        )
        act_no_phone = self.partner_nophone.activity_schedule(
            activity_type_id=call_type.id,
            summary="Call without number",
            date_deadline=today,
            user_id=self.env.uid,
        )

        queue = self.env["mail.activity"].get_today_call_activities()
        queue_ids = [a["id"] for a in queue]
        self.assertIn(act_overdue.id, queue_ids)
        self.assertIn(act_today.id, queue_ids)
        self.assertNotIn(act_future.id, queue_ids)
        self.assertNotIn(act_todo.id, queue_ids)
        self.assertNotIn(act_no_phone.id, queue_ids)

        # Search filtering inside activities queue
        filtered = self.env["mail.activity"].get_today_call_activities(search_terms="contract")
        self.assertEqual([a["id"] for a in filtered], [act_overdue.id])

        # Removing from queue via mixin
        self.partner_zoe.delete_call_in_queue()
        self.assertFalse(act_overdue.exists())

    def test_contacts_bulk_create_call_activity_action(self):
        """A4: Add to activity queue creates phonecall activity and rejects phone-less contacts."""
        from odoo.exceptions import UserError

        created = self.partner_camille.create_call_activity()
        self.assertEqual(len(created), 1)
        self.assertEqual(created.activity_type_id.category, "phonecall")
        # Calling again when already queued is idempotent
        second = self.partner_camille.create_call_activity()
        self.assertFalse(second)

        with self.assertRaisesRegex(UserError, "No Phone Person"):
            (self.partner_camille | self.partner_nophone).create_call_activity()

    def test_activity_store_partner_keyed_by_model_and_id(self):
        """R56.1: same numeric res_id on different models never shares a partner."""
        call_type = self.env["voip.activity.mixin"]._voip_ensure_phonecall_activity_type()
        today = fields.Date.context_today(self.env.user)
        shared = None
        for user in self.env["res.users"].search([]):
            partner = self.env["res.partner"].browse(user.id).exists()
            if partner and partner != user.partner_id:
                shared = (user, partner)
                break
        if not shared:
            self.skipTest("no shared numeric id across res.users and res.partner")
        user, partner = shared
        partner_act = partner.activity_schedule(
            activity_type_id=call_type.id,
            summary="Call partner",
            date_deadline=today,
            user_id=self.env.uid,
        )
        user_act = user.activity_schedule(
            activity_type_id=call_type.id,
            summary="Call user same id",
            date_deadline=today,
            user_id=self.env.uid,
        )
        self.assertEqual(partner_act.res_model, "res.partner")
        self.assertEqual(user_act.res_model, "res.users")
        self.assertEqual(partner_act.res_id, user_act.res_id)
        stored = (partner_act | user_act)._store_voip_fields()
        by_id = {row["id"]: row for row in stored}
        self.assertEqual(by_id[partner_act.id]["partner"]["id"], partner.id)
        self.assertEqual(by_id[user_act.id]["partner"]["id"], user.partner_id.id)
        self.assertNotEqual(
            by_id[partner_act.id]["partner"]["id"], by_id[user_act.id]["partner"]["id"]
        )

    def test_activity_search_tolerates_missing_partner_and_uses_summary(self):
        """R56.3/R62.3: activity search works without a partner and searches the summary."""
        call_type = self.env["voip.activity.mixin"]._voip_ensure_phonecall_activity_type()
        if "hr.department" not in self.env:
            self.skipTest("hr.department not installed in this module set")
        department = self.env["hr.department"].create({"name": "VoIP Missing Partner Dept"})
        activity = department.activity_schedule(
            activity_type_id=call_type.id,
            summary="Quarterly renewal call",
            date_deadline=fields.Date.context_today(self.env.user),
            user_id=self.env.uid,
        )
        activity.write({"phone": "+1 415 555 0199"})
        stored = activity._store_voip_fields()
        self.assertEqual(len(stored), 1)
        self.assertFalse(stored[0]["partner"])
        found = self.env["mail.activity"].get_today_call_activities(search_terms="renewal")
        self.assertIn(activity.id, [row["id"] for row in found])

    def test_activity_done_notifies_all_linked_calls(self):
        """R56.2: marking a phonecall activity done notifies every linked call."""
        from unittest.mock import patch

        call_type = self.env["voip.activity.mixin"]._voip_ensure_phonecall_activity_type()
        activity = self.partner_zoe.activity_schedule(
            activity_type_id=call_type.id,
            summary="Multi call done",
            date_deadline=fields.Date.context_today(self.env.user),
            user_id=self.env.uid,
        )
        Call = self.env["voip.call"]
        call_one = Call.create(
            {
                "phone_number": "+1 415 555 0101",
                "direction": "outgoing",
                "state": "calling",
                "activity_id": activity.id,
                "partner_id": self.partner_zoe.id,
            }
        )
        call_two = Call.create(
            {
                "phone_number": "+1 415 555 0102",
                "direction": "outgoing",
                "state": "calling",
                "activity_id": activity.id,
                "partner_id": self.partner_zoe.id,
            }
        )
        self.assertEqual(activity.call_ids, call_one | call_two)
        CallModel = type(Call)
        notified = []
        original = CallModel._notify_call_update

        def spy(records, *args, **kwargs):
            notified.append(tuple(records.ids))
            return original(records, *args, **kwargs)

        with patch.object(CallModel, "_notify_call_update", spy):
            activity.action_done()
        notified_ids = {cid for ids in notified for cid in ids}
        self.assertIn(call_one.id, notified_ids)
        self.assertIn(call_two.id, notified_ids)
