# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import json
from datetime import datetime, timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMarketingAutomationBackend(TransactionCase):
    """Verify core backend scenarios A1-A13, A15-A17, templates, and flow builder RPCs."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.partner_model = cls.env.ref("base.model_res_partner")
        cls.email_field = cls.env["ir.model.fields"]._get("res.partner", "email_normalized")
        cls.marketing_group = cls.env.ref(
            "marketing_automation.group_marketing_automation_user"
        )
        cls.regular_user = cls.env["res.users"].create({
            "name": "MkAuto User",
            "login": "mkauto_regular_user",
            "email": "mkauto.user@test.example",
            "group_ids": [Command.set([cls.marketing_group.id])],
        })

    def _make_campaign(self, title: str, **extra):
        vals = {
            "title": title,
            "name": title,
            "model_id": self.partner_model.id,
            "enroll_type": "domain",
            "enroll_domain": "[]",
        }
        vals.update(extra)
        return self.env["marketing.campaign"].create(vals)

    def _make_mailing(self, campaign, subject: str, body: str = "<p>Hello!</p>"):
        return self.env["mailing.mailing"].create({
            "subject": subject,
            "body_arch": body,
            "body_html": body,
            "campaign_id": campaign.utm_campaign_id.id,
            "mailing_model_id": campaign.model_id.id,
            "mailing_type": "mail",
            "use_in_marketing_automation": True,
            "state": "done",
        })

    def test_a01_start_requires_activity_and_triggers_cron(self) -> None:
        camp = self._make_campaign("A1 Start Check")
        with self.assertRaises(ValidationError):
            camp.action_start_campaign()

        mailing = self._make_mailing(camp, "A1 Subject")
        self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Root Email",
            "activity_type": "mail",
            "mass_mailing_id": mailing.id,
            "trigger_type": "begin",
        })
        cron = self.env.ref("marketing_automation.ir_cron_campaign_sync_participants")
        before = self.env["ir.cron.trigger"].search_count([("cron_id", "=", cron.id)])
        camp.action_start_campaign()
        self.assertEqual(camp.state, "running")
        after = self.env["ir.cron.trigger"].search_count([("cron_id", "=", cron.id)])
        self.assertGreater(after, before)

        # Archiving automatically forces state to stopped
        camp.write({"active": False})
        self.assertEqual(camp.state, "stopped")

    def test_a02_deduplication_via_unique_email(self) -> None:
        tag = "a02-dedup"
        p1 = self.env["res.partner"].create({"name": f"{tag}-1", "email": "dup@dedup.example"})
        p2 = self.env["res.partner"].create({"name": f"{tag}-2", "email": "DUP@dedup.example"})
        p3 = self.env["res.partner"].create({"name": f"{tag}-3", "email": "solo@dedup.example"})
        camp = self._make_campaign(
            "A2 Dedup Campaign",
            enroll_domain=repr([("id", "in", [p1.id, p2.id, p3.id])]),
            enroll_unique_field_id=self.email_field.id,
        )
        root = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Log Start",
            "activity_type": "log_note",
            "log_note_body": "Started",
            "trigger_type": "begin",
        })
        camp.action_start_campaign()
        enrolled = camp.action_synchronize_participants()
        self.assertEqual(enrolled, 2)
        self.assertEqual(camp.running_participant_count, 2)
        traces = self.env["marketing.trace"].search([("activity_id", "=", root.id)])
        self.assertEqual(len(traces), 2)
        self.assertEqual(set(traces.mapped("state")), {"scheduled"})

    def test_a03_reject_non_matching_and_unlink_deleted(self) -> None:
        p_drop = self.env["res.partner"].create(
            {"name": "Drop Me", "email": "drop@a03.example", "comment": "keep"}
        )
        p_del = self.env["res.partner"].create(
            {"name": "Delete Me", "email": "del@a03.example", "comment": "keep"}
        )
        camp = self._make_campaign(
            "A3 Sync Cleanup",
            enroll_domain=repr([
                ("id", "in", [p_drop.id, p_del.id]),
                ("comment", "ilike", "keep"),
            ]),
        )
        self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Delayed Note",
            "activity_type": "log_note",
            "log_note_body": "Hi",
            "trigger_type": "begin",
            "interval_number": 5,
            "interval_type": "days",
        })
        camp.action_start_campaign()
        camp.action_synchronize_participants()
        part_drop = camp.participant_ids.filtered(lambda p: p.res_id == p_drop.id)
        part_del = camp.participant_ids.filtered(lambda p: p.res_id == p_del.id)

        p_drop.write({"comment": "removed"})
        p_del.unlink()

        camp.action_synchronize_participants()
        self.assertEqual(part_drop.state, "rejected")
        self.assertEqual(part_drop.trace_ids.state, "canceled")
        self.assertTrue(part_drop.trace_ids.state_msg)
        self.assertEqual(part_del.state, "unlinked")
        self.assertEqual(part_del.trace_ids.state, "canceled")
        self.assertTrue(part_del.trace_ids.state_msg)

    def test_a04_email_click_implies_open_and_cancels_negatives(self) -> None:
        partner = self.env["res.partner"].create(
            {"name": "Clicker", "email": "clicker@a04.example"}
        )
        camp = self._make_campaign(
            "A4 Interaction Branches",
            enroll_domain=repr([("id", "=", partner.id)]),
        )
        mailing = self._make_mailing(camp, "A4 Mail")
        root = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Root Mail",
            "activity_type": "mail",
            "mass_mailing_id": mailing.id,
            "trigger_type": "begin",
        })
        branches = {}
        for ttype, delay in (
            ("mail_open", 2),
            ("mail_not_open", 24),
            ("mail_click", 0),
            ("mail_not_click", 24),
            ("mail_reply", 1),
            ("mail_not_reply", 48),
            ("mail_bounce", 1),
        ):
            branches[ttype] = self.env["marketing.activity"].create({
                "campaign_id": camp.id,
                "name": f"Branch {ttype}",
                "activity_type": "log_note",
                "log_note_body": f"Triggered {ttype}",
                "parent_id": root.id,
                "trigger_type": ttype,
                "triggering_activity_id": root.id,
                "interval_number": delay,
                "interval_type": "hours",
            })
        camp.action_start_campaign()
        camp.action_synchronize_participants()
        camp.action_execute_activities()

        part = camp.participant_ids[:1]
        root_trace = part.trace_ids.filtered(lambda t: t.activity_id == root)
        self.assertEqual(root_trace.state, "processed")

        m_trace = self.env["mailing.trace"].create({
            "mass_mailing_id": mailing.id,
            "marketing_trace_id": root_trace.id,
            "model": "res.partner",
            "res_id": partner.id,
            "email": partner.email,
            "trace_status": "sent",
        })
        m_trace.set_clicked()

        evts = set(root_trace.processed_triggers.split(","))
        self.assertTrue({"mail_open", "mail_click"}.issubset(evts))
        self.assertEqual(
            part.trace_ids.filtered(lambda t: t.activity_id == branches["mail_not_open"]).state,
            "canceled",
        )
        self.assertEqual(
            part.trace_ids.filtered(lambda t: t.activity_id == branches["mail_not_click"]).state,
            "canceled",
        )
        self.assertEqual(
            part.trace_ids.filtered(lambda t: t.activity_id == branches["mail_click"]).state,
            "processed",
        )
        open_tr = part.trace_ids.filtered(lambda t: t.activity_id == branches["mail_open"])
        self.assertEqual(open_tr.state, "scheduled")
        self.assertTrue(open_tr.schedule_date)

    def test_a05_global_reply_path_with_early_end(self) -> None:
        partner = self.env["res.partner"].create(
            {"name": "Replier", "email": "replier@a05.example"}
        )
        camp = self._make_campaign(
            "A5 Global Reply",
            enroll_domain=repr([("id", "=", partner.id)]),
            collect_reply_early_end=True,
        )
        mailing = self._make_mailing(camp, "A5 Mail")
        root = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Initial Outreach",
            "activity_type": "mail",
            "mass_mailing_id": mailing.id,
            "trigger_type": "begin",
        })
        pending_child = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Later Followup",
            "activity_type": "log_note",
            "log_note_body": "Should cancel on reply",
            "parent_id": root.id,
            "trigger_type": "activity",
            "interval_number": 48,
            "interval_type": "hours",
        })
        reply_root = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Reply Branch Note",
            "activity_type": "log_note",
            "log_note_body": "Participant replied!",
            "trigger_type": "collect_reply",
            "interval_number": 0,
        })
        camp.action_start_campaign()
        camp.action_synchronize_participants()
        camp.action_execute_activities()

        part = camp.participant_ids[:1]
        root_trace = part.trace_ids.filtered(lambda t: t.activity_id == root)
        mt = self.env["mailing.trace"].create({
            "mass_mailing_id": mailing.id,
            "marketing_trace_id": root_trace.id,
            "model": "res.partner",
            "res_id": partner.id,
            "email": partner.email,
            "trace_status": "sent",
        })
        mt.set_replied()

        child_tr = part.trace_ids.filtered(lambda t: t.activity_id == pending_child)
        reply_tr = part.trace_ids.filtered(lambda t: t.activity_id == reply_root)
        self.assertEqual(child_tr.state, "canceled")
        self.assertEqual(reply_tr.state, "processed")
        self.assertEqual(part.state, "completed")

    def test_a06_if_else_split_interaction_and_domain(self) -> None:
        p_yes = self.env["res.partner"].create(
            {"name": "Split Yes", "email": "yes@a06.example", "city": "Ankara"}
        )
        p_no = self.env["res.partner"].create(
            {"name": "Split No", "email": "no@a06.example", "city": "Izmir"}
        )
        camp = self._make_campaign(
            "A6 Splits",
            enroll_domain=repr([("id", "in", [p_yes.id, p_no.id])]),
        )
        mailing = self._make_mailing(camp, "A6 Mail")
        root = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Welcome",
            "activity_type": "mail",
            "mass_mailing_id": mailing.id,
            "trigger_type": "begin",
        })
        inter_split = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Opened?",
            "activity_type": "split",
            "parent_id": root.id,
            "trigger_type": "mail_open",
            "triggering_activity_id": root.id,
        })
        yes_note = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Yes Note",
            "activity_type": "log_note",
            "log_note_body": "Opened branch",
            "parent_id": inter_split.id,
            "is_split_no": False,
            "trigger_type": "activity",
            "interval_number": 5,
            "interval_type": "hours",
        })
        # Leave No branch empty to verify auto-completion!
        camp.action_start_campaign()
        camp.action_synchronize_participants()
        camp.action_execute_activities()

        part_yes = camp.participant_ids.filtered(lambda p: p.res_id == p_yes.id)
        part_no = camp.participant_ids.filtered(lambda p: p.res_id == p_no.id)
        part_yes.trace_ids.filtered(lambda t: t.activity_id == root).write(
            {"processed_triggers": "mail_open"}
        )
        split_traces = camp.participant_ids.mapped("trace_ids").filtered(
            lambda t: t.activity_id == inter_split
        )
        inter_split.execute_on_traces(split_traces)
        self.assertTrue(part_yes.trace_ids.filtered(lambda t: t.activity_id == yes_note))
        self.assertFalse(part_no.trace_ids.filtered(lambda t: t.activity_id == yes_note))
        self.assertEqual(part_no.state, "completed")

        # Domain-based split check
        dom_camp = self._make_campaign(
            "A6 Domain Split",
            enroll_domain=repr([("id", "in", [p_yes.id, p_no.id])]),
        )
        dom_root = self.env["marketing.activity"].create({
            "campaign_id": dom_camp.id,
            "name": "Anchor",
            "activity_type": "structure",
            "trigger_type": "begin",
            "interval_number": 1,
            "interval_type": "hours",
        })
        dom_split = self.env["marketing.activity"].create({
            "campaign_id": dom_camp.id,
            "name": "In Ankara?",
            "activity_type": "split",
            "parent_id": dom_root.id,
            "trigger_type": "activity",
            "split_domain": repr([("city", "=", "Ankara")]),
        })
        ankara_act = self.env["marketing.activity"].create({
            "campaign_id": dom_camp.id,
            "name": "Ankara Step",
            "activity_type": "log_note",
            "log_note_body": "Ankara",
            "parent_id": dom_split.id,
            "is_split_no": False,
            "trigger_type": "activity",
            "interval_number": 1,
        })
        other_act = self.env["marketing.activity"].create({
            "campaign_id": dom_camp.id,
            "name": "Other Step",
            "activity_type": "log_note",
            "log_note_body": "Other",
            "parent_id": dom_split.id,
            "is_split_no": True,
            "trigger_type": "activity",
            "interval_number": 1,
        })
        dom_camp.action_start_campaign()
        dom_camp.action_synchronize_participants()
        dom_root.execute_on_traces(dom_camp.participant_ids.mapped("trace_ids"))
        dom_traces = dom_camp.participant_ids.mapped("trace_ids").filtered(
            lambda t: t.activity_id == dom_split
        )
        dom_split.execute_on_traces(dom_traces)
        py = dom_camp.participant_ids.filtered(lambda p: p.res_id == p_yes.id)
        pn = dom_camp.participant_ids.filtered(lambda p: p.res_id == p_no.id)
        self.assertTrue(py.trace_ids.filtered(lambda t: t.activity_id == ankara_act))
        self.assertFalse(py.trace_ids.filtered(lambda t: t.activity_id == other_act))
        self.assertTrue(pn.trace_ids.filtered(lambda t: t.activity_id == other_act))
        self.assertFalse(pn.trace_ids.filtered(lambda t: t.activity_id == ankara_act))

    def test_a07_condition_delay_wait_value_rescheduled_by_cron(self) -> None:
        partner = self.env["res.partner"].create(
            {"name": "Waiter", "email": "wait@a07.example", "function": "Trial"}
        )
        camp = self._make_campaign(
            "A7 Wait Value",
            enroll_domain=repr([("id", "=", partner.id)]),
        )
        root = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Start Note",
            "activity_type": "log_note",
            "log_note_body": "Begin",
            "trigger_type": "begin",
        })
        wait_step = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Wait For Paid",
            "activity_type": "log_note",
            "log_note_body": "Upgraded!",
            "parent_id": root.id,
            "trigger_type": "wait_value",
            "wait_value_domain": repr([("function", "=", "Paid")]),
            "interval_number": 3,
            "interval_type": "hours",
        })
        camp.action_start_campaign()
        camp.action_synchronize_participants()
        camp.action_execute_activities()

        part = camp.participant_ids[:1]
        w_trace = part.trace_ids.filtered(lambda t: t.activity_id == wait_step)
        w_trace.write({"schedule_date": fields.Datetime.now() - timedelta(minutes=5)})
        camp.action_execute_activities()
        self.assertEqual(w_trace.state, "waiting")

        partner.write({"function": "Paid"})
        rescheduled = self.env["marketing.activity"]._cron_update_status()
        self.assertGreaterEqual(rescheduled, 1)
        self.assertEqual(w_trace.state, "scheduled")
        self.assertGreater(w_trace.schedule_date, fields.Datetime.now() + timedelta(hours=2))

    def test_a08_time_limit_cancels_expired_trace(self) -> None:
        partner = self.env["res.partner"].create({"name": "Late", "email": "late@a08.example"})
        camp = self._make_campaign(
            "A8 Expiry",
            enroll_domain=repr([("id", "=", partner.id)]),
        )
        root = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Expiring Note",
            "activity_type": "log_note",
            "log_note_body": "Should expire",
            "trigger_type": "begin",
            "validity_duration": True,
            "validity_duration_number": 2,
            "validity_duration_type": "hours",
        })
        child = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Child Never Spawned",
            "activity_type": "log_note",
            "log_note_body": "Nope",
            "parent_id": root.id,
            "trigger_type": "activity",
        })
        camp.action_start_campaign()
        camp.action_synchronize_participants()
        trace = camp.participant_ids.trace_ids[:1]
        trace.write({"schedule_date": fields.Datetime.now() - timedelta(hours=4)})

        camp.action_execute_activities()
        self.assertEqual(trace.state, "canceled")
        self.assertFalse(camp.participant_ids.trace_ids.filtered(lambda t: t.activity_id == child))

    def test_a09_server_action_fault_isolation(self) -> None:
        p_bad = self.env["res.partner"].create({"name": "FAIL_ME", "email": "bad@a09.example"})
        p_ok = self.env["res.partner"].create({"name": "GOOD_ONE", "email": "ok@a09.example"})
        sa = self.env["ir.actions.server"].create({
            "name": "Fail On Bad Partner",
            "model_id": self.partner_model.id,
            "state": "code",
            "code": (
                "if record.name == 'FAIL_ME':\n"
                "    raise UserError('Synthetic batch error')\n"
                "record.write({'comment': 'processed_ok'})\n"
            ),
        })
        camp = self._make_campaign(
            "A9 Fault Isolation",
            enroll_domain=repr([("id", "in", [p_bad.id, p_ok.id])]),
        )
        self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Run Custom SA",
            "activity_type": "action",
            "server_action_id": sa.id,
            "trigger_type": "begin",
        })
        camp.action_start_campaign()
        camp.action_synchronize_participants()
        camp.action_execute_activities()

        tr_bad = camp.participant_ids.filtered(lambda p: p.res_id == p_bad.id).trace_ids
        tr_ok = camp.participant_ids.filtered(lambda p: p.res_id == p_ok.id).trace_ids
        self.assertEqual(tr_bad.state, "error")
        self.assertIn("Synthetic batch error", tr_bad.state_msg)
        self.assertEqual(tr_ok.state, "processed")
        self.assertIn("processed_ok", p_ok.comment or "")

    def test_a10_log_note_and_update_subscription_missing_email(self) -> None:
        mlist = self.env["mailing.list"].create({"name": "A10 Subscribers"})
        p_email = self.env["res.partner"].create({"name": "Has Mail", "email": "sub@a10.example"})
        p_nomail = self.env["res.partner"].create({"name": "No Mail", "email": False})
        camp = self._make_campaign(
            "A10 Note & Sub",
            enroll_domain=repr([("id", "in", [p_email.id, p_nomail.id])]),
        )
        note_act = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Internal Note",
            "activity_type": "log_note",
            "log_note_body": "A10 logged marker",
            "trigger_type": "begin",
        })
        sub_act = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Add to List",
            "activity_type": "subscribe_to_list",
            "subscribe_to_list_id": mlist.id,
            "subscribe_to_list_action": "add",
            "parent_id": note_act.id,
            "trigger_type": "activity",
        })
        camp.action_start_campaign()
        camp.action_synchronize_participants()
        camp.action_execute_activities()
        sub_act.execute_on_traces(
            camp.participant_ids.mapped("trace_ids").filtered(lambda t: t.activity_id == sub_act)
        )

        self.assertTrue(
            self.env["mail.message"].search([
                ("model", "=", "res.partner"),
                ("res_id", "=", p_email.id),
                ("body", "ilike", "A10 logged marker"),
            ])
        )
        tr_with = camp.participant_ids.filtered(
            lambda p: p.res_id == p_email.id
        ).trace_ids.filtered(lambda t: t.activity_id == sub_act)
        tr_without = camp.participant_ids.filtered(
            lambda p: p.res_id == p_nomail.id
        ).trace_ids.filtered(lambda t: t.activity_id == sub_act)
        self.assertEqual(tr_with.state, "processed")
        self.assertEqual(tr_without.state, "canceled")
        self.assertTrue(
            self.env["mailing.subscription"].search([
                ("list_id", "=", mlist.id),
                ("contact_id.email_normalized", "=", "sub@a10.example"),
                ("opt_out", "=", False),
            ])
        )

    def test_a11_event_subscribed_to_list_enroll_and_reject(self) -> None:
        mlist = self.env["mailing.list"].create({"name": "A11 Event List"})
        partner = self.env["res.partner"].create(
            {"name": "Subscriber", "email": "ev@a11.example"}
        )
        contact = self.env["mailing.contact"].create({
            "name": partner.name,
            "email": partner.email,
            "partner_id": partner.id,
        })
        camp = self._make_campaign(
            "A11 List Event",
            enroll_type="action",
            enroll_action_type="subscribe",
            mailing_list_ids=[Command.link(mlist.id)],
        )
        self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Greet Subscriber",
            "activity_type": "log_note",
            "log_note_body": "Welcome!",
            "trigger_type": "begin",
            "interval_number": 4,
        })
        camp.action_start_campaign()

        # Subscribe via hook
        self.env["mailing.subscription"].create({
            "list_id": mlist.id,
            "contact_id": contact.id,
            "opt_out": False,
        })
        mlist._post_subscribe_hook(contact, self.env["mailing.contact"])
        part = camp.participant_ids.filtered(lambda p: p.res_id == partner.id)
        self.assertEqual(len(part), 1)
        self.assertEqual(part.state, "running")

        # Unsubscribe via hook
        self.env["mailing.subscription"].search([
            ("list_id", "=", mlist.id),
            ("contact_id", "=", contact.id),
        ]).write({"opt_out": True})
        mlist._post_subscribe_hook(self.env["mailing.contact"], contact)
        self.assertEqual(part.state, "rejected")
        self.assertEqual(part.trace_ids.state, "canceled")

    def test_a12_date_and_anniversary_enrollment(self) -> None:
        now = fields.Datetime.now()
        today = now.date()
        date_field = self.env["ir.model.fields"]._get("res.partner", "create_date")
        p_date = self.env["res.partner"].create({"name": "Date Hit", "email": "d@a12.example"})
        p_ann = self.env["res.partner"].create({"name": "Anniv Hit", "email": "a@a12.example"})
        self.env.cr.execute(
            "UPDATE res_partner SET create_date = %s WHERE id = %s",
            (now - timedelta(days=2), p_date.id),
        )
        self.env.cr.execute(
            "UPDATE res_partner SET create_date = %s WHERE id = %s",
            (now.replace(year=today.year - 3), p_ann.id),
        )
        self.env.invalidate_all()

        date_camp = self._make_campaign(
            "A12 Date",
            enroll_type="date",
            enroll_date_field_id=date_field.id,
            enroll_date_delay_number=2,
            enroll_date_delay_type="days",
            enroll_date_delay_order="after",
            enroll_domain=repr([("id", "in", [p_date.id, p_ann.id])]),
        )
        self.env["marketing.activity"].create({
            "campaign_id": date_camp.id,
            "name": "Date Note",
            "activity_type": "log_note",
            "log_note_body": "2 days after",
            "trigger_type": "begin",
        })
        date_camp.action_start_campaign()
        date_camp.action_synchronize_participants()
        self.assertEqual(date_camp.participant_ids.mapped("res_id"), [p_date.id])

        ann_camp = self._make_campaign(
            "A12 Anniversary",
            enroll_type="anniversary",
            enroll_multiple=True,
            enroll_date_field_id=date_field.id,
            enroll_date_delay_number=0,
            enroll_date_delay_type="days",
            enroll_date_delay_order="after",
            enroll_domain=repr([("id", "in", [p_date.id, p_ann.id])]),
        )
        self.env["marketing.activity"].create({
            "campaign_id": ann_camp.id,
            "name": "Anniv Note",
            "activity_type": "log_note",
            "log_note_body": "Happy anniversary",
            "trigger_type": "begin",
        })
        ann_camp.action_start_campaign()
        ann_camp.action_synchronize_participants()
        self.assertEqual(ann_camp.participant_ids.mapped("res_id"), [p_ann.id])
        self.assertTrue(ann_camp.participant_ids.anniversary_dt)

        # Same-year re-run skips duplicate; shifting to prior year enables re-enrollment
        ann_camp.action_synchronize_participants()
        self.assertEqual(len(ann_camp.participant_ids), 1)
        ann_camp.participant_ids.write({
            "anniversary_dt": fields.Datetime.now().replace(year=today.year - 1)
        })
        ann_camp.action_synchronize_participants()
        self.assertEqual(len(ann_camp.participant_ids), 2)

    def test_a13_working_calendar_scheduling(self) -> None:
        from ..models.domain_guard import plan_schedule_datetime

        calendar = self.env["resource.calendar"].create({
            "name": "Mon-Fri 09-17 UTC",
            "attendance_ids": [
                Command.create({
                    "dayofweek": str(d),
                    "hour_from": 9.0,
                    "hour_to": 17.0,
                })
                for d in range(5)
            ],
        })
        # Friday 2026-12-04 16:00 UTC + 4 working hours -> Monday 2026-12-07 12:00 UTC
        friday_late = datetime(2026, 12, 4, 16, 0, 0)
        planned_h = plan_schedule_datetime(friday_late, 4, "hours", calendar=calendar)
        self.assertEqual(planned_h.weekday(), 0)
        self.assertEqual(planned_h.hour, 12)
        # Naive addition would have been Friday 20:00
        self.assertNotEqual(planned_h, friday_late + timedelta(hours=4))

        # Friday + 1 working day skips weekend
        planned_d = plan_schedule_datetime(friday_late, 1, "days", calendar=calendar)
        self.assertNotIn(planned_d.weekday(), (5, 6))

    def test_a15_duplicate_and_integrity_guards(self) -> None:
        camp = self._make_campaign("A15 Original")
        mailing = self._make_mailing(camp, "A15 Mailing")
        root = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Root Mail",
            "activity_type": "mail",
            "mass_mailing_id": mailing.id,
            "trigger_type": "begin",
        })
        self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Child Open",
            "activity_type": "log_note",
            "log_note_body": "Opened",
            "parent_id": root.id,
            "trigger_type": "mail_open",
            "triggering_activity_id": root.id,
        })
        camp.action_start_campaign()
        clone = camp.copy()
        self.assertEqual(clone.state, "draft")
        self.assertEqual(clone.total_participant_count, 0)
        self.assertNotEqual(clone.webhook_uuid, camp.webhook_uuid)
        self.assertEqual(len(clone.marketing_activity_ids), 2)
        c_root = clone.marketing_activity_ids.filtered(lambda a: not a.parent_id)
        c_child = clone.marketing_activity_ids.filtered("parent_id")
        self.assertEqual(c_child.parent_id, c_root)
        self.assertEqual(c_child.triggering_activity_id, c_root)
        self.assertNotEqual(c_root.mass_mailing_id, mailing)
        self.assertEqual(c_root.mass_mailing_id.campaign_id, clone.utm_campaign_id)

        # Guards: delete mailing, retry failed, delete UTM, restricted domain
        with self.assertRaises(UserError):
            mailing.unlink()
        with self.assertRaises(UserError):
            mailing.action_retry_failed()
        with self.assertRaises(UserError):
            camp.utm_campaign_id.unlink()

        # Use a group_system restricted field (webhook_log_calls) to verify domain guard
        camp_model = self.env.ref("marketing_automation.model_marketing_campaign")
        with self.assertRaises(ValidationError):
            self.env["marketing.campaign"].create({
                "title": "Bad Filter",
                "model_id": camp_model.id,
                "enroll_domain": repr([("webhook_log_calls", "=", True)]),
            })

    def test_a16_launch_test_isolation_and_supersede(self) -> None:
        partner = self.env["res.partner"].create(
            {"name": "Tester", "email": "tester@a16.example"}
        )
        camp = self._make_campaign("A16 Test Flow")
        mailing = self._make_mailing(camp, "A16 Mail")
        self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Send Test Mail",
            "activity_type": "mail",
            "mass_mailing_id": mailing.id,
            "trigger_type": "begin",
            "interval_number": 2,
        })
        wiz1 = self.env["marketing.campaign.test"].create(
            {"campaign_id": camp.id, "res_id": partner.id}
        )
        act1 = wiz1.action_launch_test()
        p_test_1 = self.env["marketing.participant"].browse(act1["res_id"])
        self.assertTrue(p_test_1.is_test)
        self.assertEqual(camp.total_participant_count, 0)
        self.assertEqual(camp.test_participant_count, 1)

        # Execute test trace manually & verify excluded from mailing seen list
        p_test_1.trace_ids.action_execute()
        self.assertEqual(p_test_1.state, "completed")
        self.assertNotIn("tester@a16.example", mailing._get_seen_list())

        # Second running test supersedes an earlier running test
        wiz2 = self.env["marketing.campaign.test"].create(
            {"campaign_id": camp.id, "res_id": partner.id}
        )
        p_test_2 = self.env["marketing.participant"].browse(wiz2.action_launch_test()["res_id"])
        self.assertEqual(p_test_2.state, "running")
        wiz3 = self.env["marketing.campaign.test"].create(
            {"campaign_id": camp.id, "res_id": partner.id}
        )
        p_test_3 = self.env["marketing.participant"].browse(wiz3.action_launch_test()["res_id"])
        self.assertEqual(p_test_2.state, "completed")
        self.assertEqual(p_test_3.state, "running")

    def test_a17_trace_sync_delay_update_and_new_child(self) -> None:
        partner = self.env["res.partner"].create({"name": "Syncer", "email": "sync@a17.example"})
        camp = self._make_campaign(
            "A17 Trace Sync",
            enroll_domain=repr([("id", "=", partner.id)]),
        )
        mailing = self._make_mailing(camp, "A17 Mail")
        root = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Root Mail",
            "activity_type": "mail",
            "mass_mailing_id": mailing.id,
            "trigger_type": "begin",
        })
        camp.action_start_campaign()
        camp.action_synchronize_participants()
        camp.action_execute_activities()
        part = camp.participant_ids[:1]
        self.assertEqual(part.state, "completed")

        # Mark open event already recorded on root trace
        root_tr = part.trace_ids.filtered(lambda t: t.activity_id == root)
        root_tr.write({"processed_triggers": "mail_open"})

        # Add a regular new child AND a negative mail_not_open child after open already fired
        new_child = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "New Followup",
            "activity_type": "log_note",
            "log_note_body": "Added later",
            "parent_id": root.id,
            "trigger_type": "activity",
            "interval_number": 5,
            "interval_type": "hours",
        })
        neg_child = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Not Opened Later",
            "activity_type": "log_note",
            "log_note_body": "Should skip",
            "parent_id": root.id,
            "trigger_type": "mail_not_open",
            "triggering_activity_id": root.id,
            "interval_number": 24,
            "interval_type": "hours",
        })
        self.assertTrue(camp.require_sync)
        camp.action_synchronize_traces()
        self.assertEqual(part.state, "running")
        self.assertFalse(camp.require_sync)

        tr_new = part.trace_ids.filtered(lambda t: t.activity_id == new_child)
        self.assertEqual(len(tr_new), 1)
        self.assertFalse(part.trace_ids.filtered(lambda t: t.activity_id == neg_child))

        # Changing delay recalculates future scheduled timestamp
        old_dt = tr_new.schedule_date
        new_child.write({"interval_number": 48, "interval_type": "hours"})
        camp.action_synchronize_traces()
        self.assertGreater(tr_new.schedule_date, old_dt + timedelta(hours=30))

        # Running sync again never duplicates traces
        camp.action_synchronize_traces()
        self.assertEqual(len(part.trace_ids.filtered(lambda t: t.activity_id == new_child)), 1)

    def test_builtin_templates_and_flow_builder_rpcs(self) -> None:
        info = self.env["marketing.campaign"].get_campaign_templates_info()
        self.assertEqual(
            set(info.keys()),
            {"hot_contacts", "commercial_prospection", "welcome", "double_opt_in"},
        )
        for key in info:
            act = self.env["marketing.campaign"].get_action_marketing_campaign_from_template(key)
            camp = self.env["marketing.campaign"].browse(act["res_id"])
            self.assertTrue(camp.exists())
            self.assertTrue(camp.marketing_activity_ids)
            self.assertTrue(camp.view_coordinates.get("trigger"))

        # Flow builder RPC validation & node deletion
        c = self._make_campaign("Builder Test")
        with self.assertRaises(ValidationError):
            c.add_step_after("split", False)
        with self.assertRaises(ValidationError):
            c.add_step_after("trigger", False)
        res = c.add_step_after("delay", False)
        delay_act = self.env["marketing.activity"].browse(res["res_id"])
        self.assertEqual(delay_act.interval_number, 1)
        res2 = c.add_step_after("log_note", delay_act.id, {"log_note_body": "Step 2"})
        note_act = self.env["marketing.activity"].browse(res2["res_id"])
        c.add_step_before("delay", note_act.id)
        self.assertEqual(note_act.interval_number, 1)
        note_act.action_delete_step("delay")
        self.assertEqual(note_act.interval_number, 0)
        note_act.action_delete_step("activity")
        self.assertFalse(note_act.exists())

    def test_non_admin_webhook_access_error(self) -> None:
        user_env = self.env(user=self.regular_user)
        with self.assertRaises(AccessError):
            user_env["marketing.campaign"].create({
                "title": "Blocked Webhook",
                "model_id": self.partner_model.id,
                "enroll_type": "webhook",
            })
        admin_wh = self._make_campaign("Admin Webhook", enroll_type="webhook")
        with self.assertRaises(AccessError):
            admin_wh.with_user(self.regular_user).write({"webhook_allow_create": True})
        with self.assertRaises(AccessError):
            admin_wh.with_user(self.regular_user).action_rotate_webhook_uuid()

    def test_live_mode_mail_execution_and_save_back_action(self) -> None:
        """Regression test for F2 (save_and_back payload) and F3 (no commit inside savepoint)."""
        from unittest.mock import patch

        from odoo import modules

        partner = self.env["res.partner"].create(
            {"name": "Live Mail Target", "email": "live.target@example.org"}
        )
        camp = self._make_campaign("Live Mode Mail Regression")
        mailing = self._make_mailing(camp, "Welcome Regression Email")
        root = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Send Welcome",
            "activity_type": "mail",
            "mass_mailing_id": mailing.id,
            "trigger_type": "begin",
        })
        followup = self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Followup Note",
            "activity_type": "log_note",
            "log_note_body": "Queued after welcome mail",
            "parent_id": root.id,
            "trigger_type": "activity",
            "interval_number": 2,
            "interval_type": "hours",
        })

        # F2: action_save_and_go_back emits campaign_id fallback parameter
        back_act = mailing.action_save_and_go_back()
        self.assertEqual(back_act["tag"], "marketing_automation.save_and_back")
        self.assertEqual(back_act["params"].get("campaign_id"), camp.id)

        # F3: executing a mail trace with current_test=False must never call cr.commit()
        wiz = self.env["marketing.campaign.test"].create(
            {"campaign_id": camp.id, "res_id": partner.id}
        )
        participant = self.env["marketing.participant"].browse(wiz.action_launch_test()["res_id"])
        root_trace = participant.trace_ids.filtered(lambda t: t.activity_id == root)

        def _forbid_commit():
            raise AssertionError("Pending savepoints not released, cannot commit!")

        with (
            patch.object(modules.module, "current_test", False),
            patch.object(self.env.cr, "commit", side_effect=_forbid_commit),
        ):
            root_trace.action_execute()

        self.assertEqual(root_trace.state, "processed", root_trace.state_msg)
        self.assertTrue(root_trace.mailing_trace_ids)
        self.assertEqual(mailing.state, "done")
        child_trace = participant.trace_ids.filtered(lambda t: t.activity_id == followup)
        self.assertEqual(len(child_trace), 1)
        self.assertEqual(child_trace.state, "scheduled")
        self.assertEqual(participant.state, "running")


@tagged("post_install", "-at_install")
class TestMarketingAutomationWebhookHTTP(HttpCase):
    """Verify A14 live and dry-run /test stateless JSON-2 webhook endpoints."""

    def test_a14_webhook_live_and_test_dry_run(self) -> None:
        partner_model = self.env.ref("base.model_res_partner")
        camp = self.env["marketing.campaign"].create({
            "title": "A14 HTTP Webhook",
            "name": "A14 HTTP Webhook",
            "model_id": partner_model.id,
            "enroll_type": "webhook",
            "webhook_allow_create": True,
        })
        self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Log Webhook Arrival",
            "activity_type": "log_note",
            "log_note_body": "Arrived via webhook",
            "trigger_type": "begin",
        })
        base_path = f"/mkauto/webhook/{camp.id}/{camp.webhook_uuid}"
        payload = {
            "search_domain": [["email", "=", "new-hook@a14.example"]],
            "create_values": {
                "name": "Hook Contact",
                "email": "new-hook@a14.example",
                "nonexistent_ignored_field": "ignored",
            },
        }
        headers = {"Content-Type": "application/json"}

        # Live route returns 404 while Draft
        resp_draft_live = self.url_open(base_path, data=json.dumps(payload), headers=headers)
        self.assertEqual(resp_draft_live.status_code, 404)

        # Dry-run /test route works in Draft, echoes IDs, and rolls back created partner
        resp_test = self.url_open(f"{base_path}/test", data=json.dumps(payload), headers=headers)
        self.assertEqual(resp_test.status_code, 200)
        body_test = resp_test.json()
        self.assertEqual(body_test.get("status"), "ok")
        self.assertIn("Created IDs:", body_test.get("msg", ""))
        self.assertFalse(
            self.env["res.partner"].search([("email", "=", "new-hook@a14.example")])
        )

        # Bad token returns 404
        resp_bad_tok = self.url_open(
            f"/mkauto/webhook/{camp.id}/wrong-uuid/test",
            data=json.dumps(payload),
            headers=headers,
        )
        self.assertEqual(resp_bad_tok.status_code, 404)

        # Start campaign -> live route creates sanitized record and enrolls it
        camp.action_start_campaign()
        resp_live = self.url_open(base_path, data=json.dumps(payload), headers=headers)
        self.assertEqual(resp_live.status_code, 200)
        self.assertEqual(resp_live.json().get("status"), "ok")
        created_partner = self.env["res.partner"].search([("email", "=", "new-hook@a14.example")])
        self.assertEqual(len(created_partner), 1)
        self.assertIn(created_partner.id, camp.participant_ids.mapped("res_id"))

        # Empty payload returns HTTP 500
        resp_empty = self.url_open(base_path, data=json.dumps({}), headers=headers)
        self.assertEqual(resp_empty.status_code, 500)
