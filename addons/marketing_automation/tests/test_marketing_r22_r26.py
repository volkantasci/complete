# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMarketingAutomationR22R26(TransactionCase):
    """R22 re-enrollment, R23 sync cron, R24 anniversary matching, R25/R26 views."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.partner_model = cls.env.ref("base.model_res_partner")
        cls.date_field = cls.env["ir.model.fields"]._get("res.partner", "create_date")

    def _make_campaign(self, title, **extra):
        vals = {
            "title": title,
            "name": title,
            "model_id": self.partner_model.id,
            "enroll_type": "domain",
            "enroll_domain": "[]",
        }
        vals.update(extra)
        return self.env["marketing.campaign"].create(vals)

    def _add_root(self, camp):
        return self.env["marketing.activity"].create({
            "campaign_id": camp.id,
            "name": "Root",
            "activity_type": "log_note",
            "log_note_body": "Hello",
            "trigger_type": "begin",
        })

    def test_r22_manual_re_enrollment_eligibility_across_triggers(self):
        partner = self.env["res.partner"].create({"name": "R22 Contact"})
        # Campaign without re-enroll: completed participant blocks manual add
        no_reenroll = self._make_campaign(
            "R22 No Re-enroll", enroll_type="on_demand", enroll_domain=repr([])
        )
        self._add_root(no_reenroll)
        res = no_reenroll.action_add_participants_manually("res.partner", [partner.id])
        self.assertEqual(res["enrolled_count"], 1)
        part = self.env["marketing.participant"].browse(res["participant_ids"][0])
        part.action_set_completed()
        res_again = no_reenroll.action_add_participants_manually("res.partner", [partner.id])
        self.assertEqual(res_again["enrolled_count"], 0)

        # Campaign with re-enroll and non-filter trigger: completed participant re-enrolls
        reenroll = self._make_campaign(
            "R22 Re-enroll",
            enroll_type="on_demand",
            enroll_multiple=True,
            enroll_domain=repr([]),
        )
        self._add_root(reenroll)
        res = reenroll.action_add_participants_manually("res.partner", [partner.id])
        self.assertEqual(res["enrolled_count"], 1)
        part = self.env["marketing.participant"].browse(res["participant_ids"][0])
        part.action_set_completed()
        res_again = reenroll.action_add_participants_manually("res.partner", [partner.id])
        self.assertEqual(res_again["enrolled_count"], 1)
        # A running participant is never duplicated
        res_running = reenroll.action_add_participants_manually("res.partner", [partner.id])
        self.assertEqual(res_running["enrolled_count"], 0)
        # A rejected completed participant also re-enrolls on a re-enroll campaign
        running_part = self.env["marketing.participant"].browse(res_again["participant_ids"][0])
        running_part.action_set_rejected()
        res_rejected = reenroll.action_add_participants_manually("res.partner", [partner.id])
        self.assertEqual(res_rejected["enrolled_count"], 1)

        # Filter campaign with re-enroll left set still blocks completed participants
        filter_camp = self._make_campaign(
            "R22 Filter Campaign", enroll_type="domain", enroll_domain=repr([])
        )
        self._add_root(filter_camp)
        filter_camp.write({"enroll_multiple": True})
        res_f = filter_camp.action_add_participants_manually("res.partner", [partner.id])
        self.assertEqual(res_f["enrolled_count"], 1)
        f_part = self.env["marketing.participant"].browse(res_f["participant_ids"][0])
        f_part.action_set_completed()
        res_f2 = filter_camp.action_add_participants_manually("res.partner", [partner.id])
        self.assertEqual(res_f2["enrolled_count"], 0)
        # Running participant in a re-enroll non-filter campaign blocks manual add
        running = self.env["marketing.participant"].search([
            ("campaign_id", "=", reenroll.id),
            ("res_id", "=", partner.id),
            ("state", "=", "running"),
        ])
        self.assertTrue(running)
        self.assertEqual(
            reenroll.action_add_participants_manually("res.partner", [partner.id])
            ["enrolled_count"],
            0,
        )

    def test_r23_sync_cron_delay_ordering_and_failure_flag(self):
        old = datetime.now() - timedelta(days=3)
        recent_write = datetime.now() - timedelta(hours=2)
        partner = self.env["res.partner"].create({"name": "R23 Target"})
        # Never-synchronized campaign with recent write date is still selected
        never = self._make_campaign(
            "R23 Never Synced",
            state="running",
            enroll_type="domain",
            enroll_domain=repr([("id", "=", partner.id)]),
        )
        self._add_root(never)
        never.write({"last_sync_date": False})
        # Previously synchronized campaign written recently is skipped
        recent = self._make_campaign(
            "R23 Recent Sync",
            state="running",
            enroll_type="domain",
            enroll_domain=repr([("id", "=", partner.id)]),
        )
        self._add_root(recent)
        recent.write({"last_sync_date": datetime.now() - timedelta(hours=2)})
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE marketing_campaign SET write_date = %s WHERE id = %s",
            (recent_write, recent.id),
        )
        # Old campaign written three days ago is selected
        old_camp = self._make_campaign(
            "R23 Old Sync",
            state="running",
            enroll_type="domain",
            enroll_domain=repr([("id", "=", partner.id)]),
        )
        self._add_root(old_camp)
        old_camp.write({"last_sync_date": datetime.now() - timedelta(hours=2)})
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE marketing_campaign SET write_date = %s WHERE id IN %s",
            (old, (old_camp.id,)),
        )
        self.env.invalidate_all()
        calls = []
        original = type(self.env["marketing.campaign"]).action_synchronize_participants

        def _spy(self, batch_size=None):
            self.ensure_one()
            calls.append((self.id, bool(self.cron_enroll_failure_dt)))
            return 0

        with patch.object(
            type(self.env["marketing.campaign"]),
            "action_synchronize_participants",
            _spy,
        ):
            self.env["marketing.campaign"]._cron_synchronize_participants()
        ids = [c[0] for c in calls]
        self.assertIn(never.id, ids)
        self.assertIn(old_camp.id, ids)
        self.assertNotIn(recent.id, ids)
        # Oldest-written selected campaign is processed first
        self.assertEqual(ids[0], old_camp.id)
        # Failure timestamp was written before synchronizing each campaign
        self.assertTrue(all(flag for _cid, flag in calls))
        # Parameter configures the delay window (24h makes the recent one eligible)
        self.env["ir.config_parameter"].sudo().set_int(
            "marketing_automation.cron_sync_delay_hours", 1
        )
        calls.clear()
        with patch.object(
            type(self.env["marketing.campaign"]),
            "action_synchronize_participants",
            _spy,
        ):
            self.env["marketing.campaign"]._cron_synchronize_participants()
        self.assertIn(recent.id, [c[0] for c in calls])
        self.env["ir.config_parameter"].sudo().set_int(
            "marketing_automation.cron_sync_delay_hours", 6
        )
        self.assertTrue(original)

    def test_r23_sync_cron_early_failure_flag_on_exception(self):
        camp = self._make_campaign("R23 Failure", state="running")
        self._add_root(camp)
        seen = {}

        def _boom(self, batch_size=None):
            self.ensure_one()
            seen["failure_dt"] = self.cron_enroll_failure_dt
            raise RuntimeError("boom")

        with patch.object(
            type(self.env["marketing.campaign"]),
            "action_synchronize_participants",
            _boom,
        ):
            self.env["marketing.campaign"]._cron_synchronize_participants()
        self.assertTrue(seen["failure_dt"])
        camp.invalidate_recordset()
        self.assertTrue(camp.cron_enroll_failure_dt)

    def test_r23_activities_cron_writes_failure_only_when_set(self):
        camp = self._make_campaign("R23 Activities", state="running")
        self._add_root(camp)
        camp.write({"cron_activities_failure_dt": False})
        write_before = camp.write_date
        camp.action_execute_activities()
        camp.invalidate_recordset()
        self.assertEqual(camp.write_date, write_before)
        camp.write({"cron_activities_failure_dt": fields.Datetime.now()})
        camp.action_execute_activities()
        camp.invalidate_recordset()
        self.assertFalse(camp.cron_activities_failure_dt)

    def _sql_date(self, partner, dt):
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE res_partner SET create_date = %s WHERE id = %s", (dt, partner.id)
        )
        self.env.invalidate_all()

    def test_r24_anniversary_matching_calendar_day_month_and_year(self):
        partners = {}
        specs = {
            "feb29": datetime(2024, 2, 29, 9, 0),
            "mar01_leap": datetime(2028, 3, 1, 9, 0),
            "mar01_prev": datetime(2027, 3, 1, 9, 0),
            "dec31_leap": datetime(2028, 12, 31, 9, 0),
            "dec31_prev": datetime(2027, 12, 31, 9, 0),
            "jan01_future": datetime(2030, 1, 1, 9, 0),
            "mar02": datetime(2028, 3, 2, 9, 0),
        }
        all_ids = []
        for key, dt in specs.items():
            rec = self.env["res.partner"].create({"name": f"R24 {key}"})
            self._sql_date(rec, dt)
            partners[key] = rec.id
            all_ids.append(rec.id)
        camp = self._make_campaign(
            "R24 Anniversary",
            enroll_type="anniversary",
            enroll_multiple=True,
            enroll_date_field_id=self.date_field.id,
            enroll_date_delay_number=10,
            enroll_date_delay_type="days",
            enroll_date_delay_order="after",
            enroll_domain=repr([("id", "in", all_ids)]),
        )
        self._add_root(camp)

        def _matched(ref_year, ref_month, ref_day, hour=12, minute=0):
            ref = datetime(ref_year, ref_month, ref_day, hour, minute)
            now = ref + timedelta(days=10)
            return set(camp._compute_matching_record_ids(now))

        # 29 February reference in a leap year matches only the 29/02 contact
        self.assertEqual(_matched(2028, 2, 29), {partners["feb29"]})
        # 1 March reference matches 1 March contacts of both years
        self.assertEqual(
            _matched(2028, 3, 1),
            {partners["mar01_leap"], partners["mar01_prev"]},
        )
        # 31 December reference matches 31/12 contacts
        self.assertEqual(
            _matched(2028, 12, 31),
            {partners["dec31_leap"], partners["dec31_prev"]},
        )
        # 1 March reference in a non-leap year matches 29/02 and 1 March contacts
        self.assertEqual(
            _matched(2029, 3, 1),
            {
                partners["feb29"],
                partners["mar01_leap"],
                partners["mar01_prev"],
            },
        )
        # 2 March reference matches 2 March contacts
        self.assertEqual(_matched(2029, 3, 2), {partners["mar02"]})
        # 1 March reference at a different hour on a regular date matches no new contact
        ref_regular = datetime(2029, 2, 19, 11, 15)
        self.assertEqual(camp._compute_matching_record_ids(ref_regular + timedelta(days=10)), [])

    def test_r24_anniversary_year_range_and_stored_anniversary_dt(self):
        # Cross-year reference: now 2029-01-10 23:15 -> anniversary date 2028-12-31
        partner = self.env["res.partner"].create({"name": "R24 Cross Year"})
        self._sql_date(partner, datetime(2028, 12, 31, 9, 0))
        camp = self._make_campaign(
            "R24 Cross Year Campaign",
            enroll_type="anniversary",
            enroll_multiple=True,
            enroll_date_field_id=self.date_field.id,
            enroll_date_delay_number=10,
            enroll_date_delay_type="days",
            enroll_date_delay_order="after",
            enroll_domain=repr([("id", "=", partner.id)]),
        )
        self._add_root(camp)
        now_a = datetime(2029, 1, 10, 23, 15)
        with patch.object(fields.Datetime, "now", return_value=now_a):
            camp.with_context(mkauto_allow_temp_root_trigger=True).action_synchronize_participants()
        part = camp.participant_ids.filtered(lambda p: p.res_id == partner.id)
        self.assertEqual(len(part), 1)
        self.assertEqual(part.anniversary_dt, datetime(2028, 12, 31, 23, 15))
        # Same reference 30 minutes later does not enroll the same record again
        now_b = datetime(2029, 1, 10, 23, 45)
        with patch.object(fields.Datetime, "now", return_value=now_b):
            camp.action_synchronize_participants()
        self.assertEqual(
            len(camp.participant_ids.filtered(lambda p: p.res_id == partner.id)), 1
        )

    def test_r25_clientside_flow_view_and_step_actions(self):
        camp = self._make_campaign("R25 Steps")
        act = camp.add_step_after("log_note", False, {"log_note_body": "Hi"})
        self.assertIs(act["context"].get("canExpand"), False)
        self.assertNotIn("dialog_size", act["context"])
        delay_act = camp.add_step_after("delay", act["res_id"])
        self.assertNotIn("dialog_size", delay_act["context"])
        # Activity forms declare their own medium dialog size in arch
        for xmlid in (
            "marketing_automation.marketing_activity_view_form_delay",
            "marketing_automation.marketing_activity_view_form_log_note",
            "marketing_automation.marketing_activity_view_form_subscribe",
            "marketing_automation.marketing_activity_view_form_action",
            "marketing_automation.marketing_activity_view_form_trigger",
        ):
            view = self.env.ref(xmlid)
            arch = self.env["marketing.activity"].get_view(
                view_id=view.id, view_type="form"
            )["arch"]
            self.assertIn("dialog_size=\"md\"", arch, xmlid)
        # Server-action update form uses a large dialog and the flexible update path
        view = self.env.ref("marketing_automation.ir_actions_server_view_form_update_record")
        arch = self.env["ir.actions.server"].get_view(view_id=view.id, view_type="form")["arch"]
        self.assertIn("dialog_size=\"lg\"", arch)
        self.assertIn("o_ma_update_path", arch)
        # The trigger field is required on the trigger category, not the comparison
        for xmlid in (
            "marketing_automation.marketing_activity_view_form_split",
            "marketing_automation.marketing_activity_view_form_trigger",
        ):
            view = self.env.ref(xmlid)
            arch = self.env["marketing.activity"].get_view(
                view_id=view.id, view_type="form"
            )["arch"]
            self.assertIn('required="trigger_category"', arch, xmlid)
            self.assertNotIn("trigger_type_category == 'interaction'", arch, xmlid)

    def test_r26_campaign_options_and_failed_cron_filter(self):
        # Re-enroll option visible for on-demand, hidden for filter
        view = self.env.ref("marketing_automation.marketing_campaign_view_form_trigger")
        arch = self.env["marketing.campaign"].get_view(view_id=view.id, view_type="form")["arch"]
        self.assertIn("invisible=\"enroll_type == 'domain'\"", arch)
        self.assertNotIn("invisible=\"enroll_type in ('domain', 'on_demand')\"", arch)
        # Failed Cron filter is an OR of the two failure timestamps
        search_view = self.env.ref("marketing_automation.marketing_campaign_view_search")
        sarch = self.env["marketing.campaign"].get_view(
            view_id=search_view.id, view_type="search"
        )["arch"]
        self.assertIn(
            "'|', ('cron_enroll_failure_dt', '!=', False), "
            "('cron_activities_failure_dt', '!=', False)",
            sarch,
        )
        # On-demand campaign keeps the re-enroll flag on type change
        camp = self._make_campaign("R26 On Demand", enroll_type="on_demand")
        camp._onchange_enroll_type_reset_reenroll()
        camp.enroll_multiple = True
        camp._onchange_enroll_type_reset_reenroll()
        self.assertTrue(camp.enroll_multiple)
        filter_camp = self._make_campaign("R26 Filter", enroll_type="domain")
        filter_camp.enroll_multiple = True
        filter_camp._onchange_enroll_type_reset_reenroll()
        self.assertFalse(filter_camp.enroll_multiple)
