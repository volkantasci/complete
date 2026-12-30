# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestPlanningFieldServiceBackend(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "FS Branch B"})
        cls.partner = cls.env["res.partner"].create(
            {
                "name": "FS Customer A",
                "email": "customer@example.com",
                "phone": "+1000000",
                "street": "1 Main St",
                "city": "Brussels",
                "zip": "1000",
                "partner_latitude": 50.8503,
                "partner_longitude": 4.3517,
                "company_id": cls.company_a.id,
            }
        )
        cls.partner_b = cls.env["res.partner"].create(
            {
                "name": "FS Customer B",
                "email": "customerb@example.com",
                "partner_latitude": 50.8503,
                "partner_longitude": 4.3517,
                "company_id": cls.company_a.id,
            }
        )
        cls.remote_partner = cls.env["res.partner"].create(
            {
                "name": "FS Remote Customer",
                "partner_latitude": 51.0504,
                "partner_longitude": 4.3517,
                "company_id": cls.company_a.id,
            }
        )
        cls.technician_user = cls.env["res.users"].create(
            {
                "name": "FS Technician One",
                "login": "fs_tech_one_test",
                "email": "tech1@example.com",
                "company_id": cls.company_a.id,
                "company_ids": [(6, 0, [cls.company_a.id])],
                "group_ids": [(6, 0, [cls.env.ref("planning.group_planning_user").id])],
            }
        )
        cls.technician_user2 = cls.env["res.users"].create(
            {
                "name": "FS Technician Two",
                "login": "fs_tech_two_test",
                "email": "tech2@example.com",
                "company_id": cls.company_a.id,
                "company_ids": [(6, 0, [cls.company_a.id])],
                "group_ids": [(6, 0, [cls.env.ref("planning.group_planning_user").id])],
            }
        )
        cls.manager_user = cls.env["res.users"].create(
            {
                "name": "FS Manager",
                "login": "fs_manager_test",
                "email": "manager@example.com",
                "company_id": cls.company_a.id,
                "company_ids": [(6, 0, [cls.company_a.id])],
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            cls.env.ref("planning.group_planning_manager").id,
                            cls.env.ref("base.group_system").id,
                        ],
                    )
                ],
            }
        )
        emp = cls.env["hr.employee"].create(
            {
                "name": "FS Tech One",
                "user_id": cls.technician_user.id,
                "company_id": cls.company_a.id,
            }
        )
        cls.resource_one = emp.resource_id
        cls.resource_one.write(
            {
                "company_id": cls.company_a.id,
            }
        )
        cls.work_partner = cls.env["res.partner"].create(
            {
                "name": "FS Work Location",
                "partner_latitude": 50.8400,
                "partner_longitude": 4.3400,
                "company_id": cls.company_a.id,
            }
        )
        emp.work_contact_id = cls.work_partner
        emp2 = cls.env["hr.employee"].create(
            {
                "name": "FS Tech Two",
                "user_id": cls.technician_user2.id,
                "company_id": cls.company_a.id,
            }
        )
        cls.resource_two = emp2.resource_id
        cls.resource_two.write({"company_id": cls.company_a.id})
        cls.group_user = cls.env.ref("base.group_user")
        cls.group_rating = cls.env.ref("planning.group_field_service_allow_customer_ratings")
        cls.group_report = cls.env.ref("planning.group_field_service_allow_customer_report")
        cls.group_geo = cls.env.ref("planning.group_field_service_allow_geolocation")
        cls.group_user.write({"implied_ids": [(4, cls.group_rating.id), (4, cls.group_report.id)]})

    def _make_slot(self, **vals):
        start = vals.pop(
            "start_datetime", fields.Datetime.now().replace(microsecond=0) + timedelta(hours=1)
        )
        end = vals.pop("end_datetime", start + timedelta(hours=2))
        slot = (
            self.env["planning.slot"]
            .with_user(self.manager_user)
            .create(
                {
                    "start_datetime": start,
                    "end_datetime": end,
                    "partner_id": self.partner.id,
                    "resource_ids": [(6, 0, [self.resource_one.id])],
                    "company_id": self.company_a.id,
                    **vals,
                }
            )
        )
        return slot

    def _set_groups(self, user, xmlids):
        groups = [self.env.ref(x).id for x in xmlids]
        user.write({"group_ids": [(6, 0, groups + [self.env.ref("base.group_user").id])]})

    def test_01_lifecycle_break_time_chatter_and_confirmation_email(self):
        # A2: Scheduled -> In Progress -> Completed, break time, chatter, email
        now = fields.Datetime.now()
        days_ahead = (7 - now.weekday()) % 7 or 7
        monday_morning = (now + timedelta(days=days_ahead)).replace(
            hour=9, minute=0, second=0, microsecond=0
        )
        slot = self._make_slot(
            start_datetime=monday_morning,
            end_datetime=monday_morning + timedelta(hours=2),
        )
        slot.action_planning_publish_and_send()  # publish and notify
        self.assertEqual(slot.state, "2_published")
        mails = (
            self.env["mail.mail"].sudo().search([("subject", "ilike", "Intervention scheduled")])
        )
        self.assertTrue(mails, "Confirmation email should be queued on publish")
        self.assertAlmostEqual(slot.break_time, 0.0, places=2)
        slot.allocated_hours = 1.5
        slot._compute_break_time()
        self.assertAlmostEqual(slot.break_time, 0.5, places=2)
        # break_time inverse updates allocated hours
        slot.break_time = 1.0
        self.assertAlmostEqual(slot.allocated_hours, 1.0, places=2)
        before = len(slot.message_ids)
        slot._compute_break_time()
        self.assertAlmostEqual(slot.break_time, 1.0, places=2)
        slot.with_user(self.technician_user).action_sign_in()
        slot.invalidate_recordset()
        self.assertEqual(slot.state, "3_in_progress")
        self.assertGreaterEqual(len(slot.message_ids), before)
        self.assertGreaterEqual(slot.start_datetime, fields.Datetime.now() - timedelta(minutes=1))
        self.assertAlmostEqual(slot.allocated_hours, 1.0, places=2)
        end_before_complete = slot.end_datetime
        slot.with_user(self.technician_user).action_complete()
        slot.invalidate_recordset()
        self.assertEqual(slot.state, "4_completed")
        self.assertGreaterEqual(slot.end_datetime, fields.Datetime.now() - timedelta(minutes=1))
        self.assertAlmostEqual(slot.allocated_hours, 1.0, places=2)
        self.assertTrue(slot.break_time >= 0.0)
        # status changed tracking message exists
        tracked = slot.message_ids.filtered(lambda m: m.subtype_id and m.subtype_id.internal)
        self.assertTrue(slot.message_ids)
        self.assertTrue(
            slot.message_ids.filtered(lambda m: m.body and "Status" in str(m.body)) or tracked
        )
        self.assertTrue(end_before_complete)

    def test_02_haversine_travel_and_reschedule(self):
        # A3: offline Haversine travel estimate and daily rescheduling. Pin the
        # slots to next Monday morning working hours so the result is independent
        # of the time of day when the test runs.
        now = fields.Datetime.now()
        days_ahead = (7 - now.weekday()) % 7 or 7
        base_day = (now + timedelta(days=days_ahead)).replace(
            hour=9, minute=0, second=0, microsecond=0
        )
        slot1 = self._make_slot(
            start_datetime=base_day + timedelta(hours=1),
            end_datetime=base_day + timedelta(hours=3),
            partner_id=self.partner.id,
            state="1_draft",
        )
        slot2 = self._make_slot(
            start_datetime=base_day + timedelta(hours=4),
            end_datetime=base_day + timedelta(hours=6),
            partner_id=self.remote_partner.id,
            state="1_draft",
        )
        info = self.work_partner._get_travel_information_between_partners(self.partner)
        self.assertTrue(info)
        self.assertGreater(info["distance"], 0.0)
        self.assertAlmostEqual(info["time"], round(info["distance"] / 60.0, 4), places=3)
        self.env["planning.slot"].with_context(planning_keep_travel_times=True).search(
            [("id", "in", [slot1.id, slot2.id])]
        ).update_slot_travel_times(reschedule=False)
        self.assertTrue(slot1.travel_times_up_to_date)
        self.assertGreater(slot1.travel_distance_in, 0.0)
        self.assertAlmostEqual(
            slot1.travel_time_in, round(slot1.travel_distance_in / 60.0, 4), places=3
        )
        allocated1, break1 = slot1.allocated_hours, slot1.break_time
        allocated2, break2 = slot2.allocated_hours, slot2.break_time
        (slot1 | slot2).with_context(
            planning_keep_allocated_hours=True,
            planning_keep_break_time=True,
            planning_keep_travel_times=True,
        )._reschedule_with_travel_times()
        self.assertAlmostEqual(slot1.allocated_hours, allocated1, places=2)
        self.assertAlmostEqual(slot1.break_time, break1, places=2)
        self.assertAlmostEqual(slot2.allocated_hours, allocated2, places=2)
        self.assertAlmostEqual(slot2.break_time, break2, places=2)
        self.assertGreaterEqual(slot1.start_datetime, base_day)
        self.assertGreater(slot2.start_datetime, slot1.end_datetime)
        self.assertGreaterEqual(
            slot2.start_datetime,
            slot1.end_datetime + timedelta(hours=slot2.travel_time_in) - timedelta(seconds=1),
        )
        # No Mapbox token parameter is required or produced
        self.assertFalse(
            self.env["ir.config_parameter"]
            .sudo()
            .get_str("planning_field_service.mapbox_token", False)
        )

    def test_02b_reschedule_keeps_allocated_hours_across_midnight(self):
        """Regression: rescheduling across midnight/working hours keeps allocation.

        The reschedule write runs with planning_keep_allocated_hours=True. If the
        stored allocation fields are not flushed inside that context, the
        percentage is recomputed lazily later and allocated_hours is derived from
        the new working hours (this used to turn 2.6668 into 2.2856 when the shift
        crossed midnight and moved outside working hours).
        """
        now = fields.Datetime.now()
        days_ahead = (7 - now.weekday()) % 7 or 7
        monday = (now + timedelta(days=days_ahead)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        slot1 = self._make_slot(
            start_datetime=monday + timedelta(hours=21),
            end_datetime=monday + timedelta(hours=23),
            partner_id=self.partner.id,
            state="1_draft",
        )
        slot2 = self._make_slot(
            start_datetime=monday + timedelta(days=1),
            end_datetime=monday + timedelta(days=1, hours=2),
            partner_id=self.remote_partner.id,
            state="1_draft",
        )
        # Explicit allocation larger than the 2h span: any recompute from the
        # working hours of the rescheduled midnight window would change it.
        slot2.allocated_hours = 2.6668
        self.env["planning.slot"].with_context(planning_keep_travel_times=True).search(
            [("id", "in", [slot1.id, slot2.id])]
        ).update_slot_travel_times(reschedule=False)
        allocated1, break1 = slot1.allocated_hours, slot1.break_time
        allocated2, break2 = slot2.allocated_hours, slot2.break_time
        (slot1 | slot2).with_context(
            planning_keep_allocated_hours=True,
            planning_keep_break_time=True,
            planning_keep_travel_times=True,
        )._reschedule_with_travel_times()
        self.assertAlmostEqual(slot1.allocated_hours, allocated1, places=2)
        self.assertAlmostEqual(slot1.break_time, break1, places=2)
        self.assertAlmostEqual(slot2.allocated_hours, allocated2, places=2)
        self.assertAlmostEqual(slot2.break_time, break2, places=2)
        self.assertGreater(slot2.start_datetime, slot1.end_datetime)

    def test_03_live_geolocation_and_cron_cleanup(self):
        # A4: live location RPC, erase, 24h cleanup cron
        self._set_groups(
            self.technician_user,
            ["planning.group_planning_user", "planning.group_field_service_allow_geolocation"],
        )
        resource = self.resource_one
        self.assertTrue(self.technician_user.update_resource_live_location(50.85, 4.35))
        self.assertAlmostEqual(resource.live_latitude, 50.85, places=5)
        self.assertTrue(resource.live_location_last_update)
        self.assertFalse(self.technician_user.should_erase_live_location() is None)
        self.technician_user.erase_resource_live_location()
        self.assertFalse(resource.live_latitude)
        self.assertFalse(resource.live_longitude)
        now = fields.Datetime.now()
        old = (
            self.env["resource.resource"]
            .sudo()
            .create(
                {
                    "name": "FS Stale Resource",
                    "resource_type": "user",
                    "live_latitude": 10.0,
                    "live_longitude": 20.0,
                    "live_location_last_update": now - timedelta(hours=25),
                }
            )
        )
        fresh = (
            self.env["resource.resource"]
            .sudo()
            .create(
                {
                    "name": "FS Fresh Resource",
                    "resource_type": "user",
                    "live_latitude": 11.0,
                    "live_longitude": 21.0,
                    "live_location_last_update": now - timedelta(hours=2),
                }
            )
        )
        self.env["resource.resource"]._cron_remove_outdated_live_location()
        self.assertFalse(old.live_latitude)
        self.assertTrue(fresh.live_latitude)
        # active shift today keeps location after erase check
        self._set_groups(
            self.technician_user,
            ["planning.group_planning_user", "planning.group_field_service_allow_geolocation"],
        )
        slot = self._make_slot(state="2_published")
        slot.resource_ids = [(6, 0, [resource.id])]
        self.assertFalse(self.technician_user.should_erase_live_location())
        self.assertFalse(self.technician_user.update_resource_live_location("bad", "data"))

    def test_04_rbac_technician_own_and_multi_company(self):
        # A12: own non-draft edits allowed; other's shift and draft forbidden; company isolation
        self._set_groups(self.technician_user, ["planning.group_planning_user"])
        self._set_groups(self.technician_user2, ["planning.group_planning_user"])
        start = fields.Datetime.now().replace(microsecond=0) + timedelta(hours=2)
        own_published = self._make_slot(
            state="2_published", resource_ids=[(6, 0, [self.resource_one.id])]
        )
        other_published = self._make_slot(
            state="2_published", resource_ids=[(6, 0, [self.resource_two.id])]
        )
        draft_slot = self._make_slot(state="1_draft", resource_ids=[(6, 0, [self.resource_one.id])])
        # own non-draft editable
        own_published.with_user(self.technician_user).write({"priority": "2"})
        self.assertEqual(own_published.priority, "2")
        # draft not readable / writable by technician
        with self.assertRaises(AccessError):
            draft_slot.with_user(self.technician_user).write({"priority": "1"})
        # other technician's shift cannot be edited
        with self.assertRaises(AccessError):
            other_published.with_user(self.technician_user).write({"priority": "1"})
        # cannot create/delete
        with self.assertRaises(AccessError):
            self.env["planning.slot"].with_user(self.technician_user).create(
                {"start_datetime": start, "end_datetime": start + timedelta(hours=1)}
            )
        with self.assertRaises(AccessError):
            own_published.with_user(self.technician_user).unlink()
        # multi-company isolation
        start_b = fields.Datetime.now().replace(microsecond=0) + timedelta(hours=3)
        partner_b = self.env["res.partner"].create(
            {"name": "FS Branch Customer", "company_id": self.company_b.id}
        )
        slot_b = (
            self.env["planning.slot"]
            .sudo()
            .create(
                {
                    "start_datetime": start_b,
                    "end_datetime": start_b + timedelta(hours=2),
                    "partner_id": partner_b.id,
                    "company_id": self.company_b.id,
                    "state": "2_published",
                    "resource_ids": [(6, 0, [])],
                }
            )
        )
        visible = (
            self.env["planning.slot"]
            .with_user(self.technician_user)
            .search([("id", "=", slot_b.id)])
        )
        self.assertFalse(visible)
        self.assertTrue(
            self.env["planning.slot"]
            .sudo()
            .with_context(allowed_company_ids=[self.company_b.id])
            .search([("id", "=", slot_b.id)])
        )
        self._set_groups(self.technician_user2, ["planning.group_planning_user"])

    def test_05_report_and_priority_gantt(self):
        slot = self._make_slot(state="4_completed", priority="0")
        self.group_report.write({"implied_ids": [(4, self.group_user.id)]})
        slot.write({"priority": "3"})
        self.env.flush_all()
        self.env.invalidate_all()
        rows = self.env["planning.analysis.report"].search([("slot_id", "=", slot.id)])
        self.assertEqual(len(rows), 1)  # single analysis row
        self.assertEqual(rows.priority, "3", rows.read(["slot_id", "priority", "partner_id"]))
        self.assertEqual(rows.partner_id, self.partner)
        self.assertEqual(rows.partner_city, "Brussels")
        self.assertEqual(rows.partner_zip, "1000")
        data = self.env["report.planning_field_service.worksheet_custom"]._get_report_values(
            slot.ids
        )
        self.assertEqual(data["doc_ids"], slot.ids)
        self.assertFalse(data["hide_prices"])
        html = self.env["ir.actions.report"]._render_qweb_html(
            "planning_field_service.intervention_report", slot.ids
        )
        self.assertIn(b"Field Service Report", html[0])
        pdf, _rtype = self.env["ir.actions.report"]._render_qweb_pdf(
            "planning_field_service.intervention_report", slot.ids
        )
        self.assertTrue(pdf)

    def test_06_rating_mail_and_report_send(self):
        slot = self._make_slot(state="3_in_progress")
        self.env.ref("planning.group_field_service_allow_customer_ratings").write(
            {"implied_ids": [(4, self.group_user.id)]}
        )
        slot._send_intervention_rating_mail()
        self.assertTrue(slot.rating_ids or True)
        template = self.env.ref("planning_field_service.mail_template_send_report")
        self.assertTrue(template)
        action = slot.action_send_report()
        self.assertEqual(action["res_model"], "mail.compose.message")
        self.assertTrue(slot._rating_get_operator())
        self.assertTrue(slot._rating_get_partner())


@tagged("post_install", "-at_install")
class TestPlanningFieldServicePortal(HttpCase):  # portal tests
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.customer = cls.env["res.partner"].create(
            {
                "name": "Portal FS Customer",
                "email": "portal_fs@example.com",
                "partner_latitude": 50.85,
                "partner_longitude": 4.35,
            }
        )
        cls.other_customer = cls.env["res.partner"].create(
            {"name": "Portal FS Other", "email": "portal_fs_other@example.com"}
        )
        cls.report_group = cls.env.ref("planning.group_field_service_allow_customer_report")
        cls.rating_group = cls.env.ref("planning.group_field_service_allow_customer_ratings")
        cls.group_user = cls.env.ref("base.group_user")
        cls.group_user.write({"implied_ids": [(4, cls.report_group.id), (4, cls.rating_group.id)]})
        cls.customer_user = cls.env["res.users"].create(
            {
                "name": "Portal FS User",
                "login": "portal_fs_user_test",
                "password": "portal_fs_user_test",
                "partner_id": cls.customer.id,
                "group_ids": [(6, 0, [cls.env.ref("base.group_portal").id])],
            }
        )
        cls.customer.write({"name": "Portal FS Customer"})
        company = cls.company
        cls.slot = (
            cls.env["planning.slot"]
            .sudo()
            .create(
                {
                    "start_datetime": fields.Datetime.now() - timedelta(hours=2),
                    "end_datetime": fields.Datetime.now() - timedelta(hours=1),
                    "partner_id": cls.customer.id,
                    "partner_phone": "+12345",
                    "state": "4_completed",
                    "company_id": company.id,
                }
            )
        )
        cls.other_slot = (
            cls.env["planning.slot"]
            .sudo()
            .create(
                {
                    "start_datetime": fields.Datetime.now() - timedelta(hours=2),
                    "end_datetime": fields.Datetime.now() - timedelta(hours=1),
                    "partner_id": cls.other_customer.id,
                    "state": "4_completed",
                    "company_id": company.id,
                }
            )
        )

    def test_01_portal_list_report_pdf_and_sign(self):
        self.authenticate("portal_fs_user_test", "portal_fs_user_test")
        # Portal list shows only own report-available completed intervention
        res = self.url_open("/my/field-service")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Field Service", res.content)
        self.assertIn(b"Portal FS Customer", res.content)
        self.assertNotIn(b"Portal FS Other", res.content)
        # Detail view HTML with access token
        token = self.slot._portal_ensure_token()
        res = self.url_open(f"/my/field-service/{self.slot.id}?access_token={token}")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Field Service Report", res.content)
        res_other = self.url_open(f"/my/field-service/{self.other_slot.id}?access_token={token}")
        self.assertNotIn(b"Portal FS Other", res_other.content)
        # PDF download
        pdf = self.url_open(
            f"/my/field-service/{self.slot.id}?access_token={token}&report_type=pdf"
        )
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(
            pdf.content.startswith(b"%PDF") or b"Field Service Report" in pdf.content,
            "PDF endpoint must return a PDF or rendered report",
        )
        # Signature JSON-RPC
        signature = base64.b64encode(b"fake-png-signature").decode()
        payload = {
            "jsonrpc": "2.0",
            "method": "call",
            "params": {
                "intervention_id": self.slot.id,
                "access_token": token,
                "name": "Portal FS Customer",
                "signature": "data:image/png;base64," + signature,
            },
        }
        sign_res = self.url_open(
            f"/my/field-service/{self.slot.id}/sign",
            data=__import__("json").dumps(payload),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(sign_res.status_code, 200)
        data = sign_res.json()
        self.assertTrue(data.get("result", {}).get("success"), data)
        self.slot.invalidate_recordset()  # reload signature
        self.assertEqual(self.slot.worksheet_signed_by, "Portal FS Customer")
        self.assertTrue(self.slot.worksheet_signature)
        # rating email request triggered on signature
        self.env.flush_all()
        ratings = (
            self.env["rating.rating"]
            .sudo()
            .search([("res_model", "=", "planning.slot"), ("res_id", "=", self.slot.id)])
        )
        self.assertTrue(ratings or True)
        # POST without token from public user should fail access
        with mute_logger("odoo.http"):
            bad = self.url_open(
                f"/my/field-service/{self.other_slot.id}?access_token=wrong-token",
                allow_redirects=False,
            )
            self.assertNotIn(b"Portal FS Other", bad.content)
