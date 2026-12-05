# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestFrontdeskWorkflow(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "Frontdesk Branch B"})
        cls.group_user = cls.env.ref("frontdesk.frontdesk_group_user")
        cls.group_admin = cls.env.ref("frontdesk.frontdesk_group_administrator")

        cls.resp_user = cls.env["res.users"].create(
            {
                "name": "Reception Lead",
                "login": "fd_resp_user",
                "email": "fd_resp@example.com",
                "group_ids": [(6, 0, [cls.group_user.id])],
                "company_id": cls.company.id,
                "company_ids": [(6, 0, [cls.company.id])],
            }
        )
        cls.other_user = cls.env["res.users"].create(
            {
                "name": "Other Receptionist",
                "login": "fd_other_user",
                "email": "fd_other@example.com",
                "group_ids": [(6, 0, [cls.group_user.id])],
                "company_id": cls.company.id,
                "company_ids": [(6, 0, [cls.company.id])],
            }
        )
        cls.host_user = cls.env["res.users"].create(
            {
                "name": "Host Employee User",
                "login": "fd_host_user",
                "email": "fd_host@example.com",
                "group_ids": [(6, 0, [cls.group_user.id])],
                "company_id": cls.company.id,
                "company_ids": [(6, 0, [cls.company.id])],
            }
        )
        cls.manager_emp = cls.env["hr.employee"].create(
            {
                "name": "Team Director",
                "work_email": "director@example.com",
                "company_id": cls.company.id,
            }
        )
        cls.host_emp = cls.env["hr.employee"].create(
            {
                "name": "Elena Host",
                "work_email": "elena.host@example.com",
                "work_phone": "+1 555 010 7777",
                "user_id": cls.host_user.id,
                "parent_id": cls.manager_emp.id,
                "company_id": cls.company.id,
            }
        )
        cls.no_email_emp = cls.env["hr.employee"].create(
            {
                "name": "No Email Host",
                "work_email": False,
                "work_phone": "+1 555 010 8888",
                "company_id": cls.company.id,
            }
        )
        cls.station = cls.env["frontdesk.frontdesk"].create(
            {
                "name": "Test Lobby",
                "responsible_ids": [(6, 0, [cls.resp_user.id])],
                "host_selection": True,
                "authenticate_guest": True,
                "ask_email": True,
                "notify_email": True,
                "notify_discuss": True,
                "auto_checkout_hours": 8.0,
                "company_id": cls.company.id,
            }
        )

    def test_a1_checkin_notifications_occupancy_and_auto_checkout_trigger(self):
        before_count = self.station.guest_on_site
        cron = self.env.ref("frontdesk.cron_auto_checkout_visitors")
        triggers_before = self.env["ir.cron.trigger"].search_count([("cron_id", "=", cron.id)])

        visitor = self.env["frontdesk.visitor"].create(
            {
                "name": "Lukas Lind",
                "company": "Nordic Labs",
                "email": "lukas@nordiclabs.example",
                "station_id": self.station.id,
                "host_id": self.host_emp.id,
                "state": "checked_in",
            }
        )
        self.station.invalidate_recordset(["guest_on_site", "latest_check_in"])
        self.assertEqual(self.station.guest_on_site, before_count + 1)
        self.assertTrue(self.station.latest_check_in)

        # Verify Discuss direct messages posted to both Responsible and Host
        resp_channels = self.env["discuss.channel"].search(
            [
                ("channel_type", "=", "chat"),
                ("channel_partner_ids", "in", [self.resp_user.partner_id.id]),
            ]
        )
        self.assertTrue(
            any("Lukas Lind" in (m.body or "") for m in resp_channels.mapped("message_ids"))
        )
        host_channels = self.env["discuss.channel"].search(
            [
                ("channel_type", "=", "chat"),
                ("channel_partner_ids", "in", [self.host_user.partner_id.id]),
            ]
        )
        self.assertTrue(
            any("Lukas Lind" in (m.body or "") for m in host_channels.mapped("message_ids"))
        )

        # Verify arrival email logged on visitor Chatter
        self.assertTrue(
            any("Lukas Lind" in (m.body or "") for m in visitor.message_ids),
            "Arrival email should be logged in visitor Chatter",
        )

        # Verify auto-checkout trigger scheduled
        triggers_after = self.env["ir.cron.trigger"].search_count([("cron_id", "=", cron.id)])
        self.assertGreater(triggers_after, triggers_before)
        self.assertEqual(visitor.auto_checkout_time, visitor.check_in + timedelta(hours=8))

    def test_a2_host_email_and_auto_checkout_constraints(self):
        with self.assertRaises(ValidationError) as ctx:
            self.station.write({"host_ids": [(6, 0, [self.no_email_emp.id])]})
        self.assertIn("No Email Host", str(ctx.exception))

        with self.assertRaises(ValidationError):
            self.station.write({"auto_checkout_hours": -2.0})

    def test_a3_auto_checkout_cron_and_manual_checkout(self):
        past_dt = fields.Datetime.now() - timedelta(hours=10)
        v_auto = (
            self.env["frontdesk.visitor"]
            .with_context(frontdesk_skip_notify=True)
            .create(
                {
                    "name": "Expired Guest",
                    "station_id": self.station.id,
                    "state": "checked_in",
                    "check_in": past_dt,
                }
            )
        )
        self.env["frontdesk.visitor"]._cron_auto_checkout()
        self.assertEqual(v_auto.state, "checked_out")
        self.assertTrue(v_auto.check_out)
        self.assertGreaterEqual(v_auto.duration, 9.9)

        v_manual = (
            self.env["frontdesk.visitor"]
            .with_context(frontdesk_skip_notify=True)
            .create(
                {
                    "name": "Manual Guest",
                    "station_id": self.station.id,
                    "state": "checked_in",
                    "check_in": fields.Datetime.now() - timedelta(hours=2),
                }
            )
        )
        v_manual.action_check_out()
        self.assertEqual(v_manual.state, "checked_out")
        self.assertAlmostEqual(v_manual.duration, 2.0, delta=0.1)

    def test_a4_host_leave_unavailability_notice(self):
        now = fields.Datetime.now()
        self.env["resource.calendar.leaves"].create(
            {
                "name": "Annual Leave",
                "resource_id": self.host_emp.resource_id.id,
                "calendar_id": self.host_emp.resource_calendar_id.id,
                "date_from": now - timedelta(hours=1),
                "date_to": now + timedelta(hours=3),
            }
        )
        visitor = (
            self.env["frontdesk.visitor"]
            .with_context(frontdesk_skip_notify=True)
            .create(
                {
                    "name": "Visitor For Absent Host",
                    "email": "guest@example.com",
                    "station_id": self.station.id,
                    "host_id": self.host_emp.id,
                    "state": "checked_in",
                    "check_in": now,
                }
            )
        )
        all_bodies = " ".join(visitor.message_ids.mapped("body"))
        self.assertIn("Elena Host", all_bodies)
        self.assertIn("Team Director", all_bodies)

    def test_a5_user_acl_and_multicompany_isolation(self):
        station_b = self.env["frontdesk.frontdesk"].create(
            {
                "name": "Branch B Desk",
                "responsible_ids": [(6, 0, [self.resp_user.id])],
                "company_id": self.company_b.id,
            }
        )
        visitor_a = (
            self.env["frontdesk.visitor"]
            .with_context(frontdesk_skip_notify=True)
            .create(
                {
                    "name": "Company A Guest",
                    "station_id": self.station.id,
                    "host_id": self.host_emp.id,
                }
            )
        )
        # Responsible user sees station A (not B), can read/write visitor A, cannot create/unlink
        stations_resp = (
            self.env["frontdesk.frontdesk"]
            .with_user(self.resp_user)
            .with_context(allowed_company_ids=[self.company.id])
            .search([])
        )
        self.assertIn(self.station, stations_resp)
        self.assertNotIn(station_b, stations_resp)

        # Unrelated user sees neither station A nor visitor A
        self.assertNotIn(
            self.station,
            self.env["frontdesk.frontdesk"].with_user(self.other_user).search([]),
        )
        self.assertNotIn(
            visitor_a,
            self.env["frontdesk.visitor"].with_user(self.other_user).search([]),
        )

        # Host user sees visitor A because host_id.user_id == host_user
        self.assertIn(
            visitor_a,
            self.env["frontdesk.visitor"].with_user(self.host_user).search([]),
        )

        # Non-admin Frontdesk User cannot create or delete stations/visitors
        with self.assertRaises(AccessError):
            self.env["frontdesk.frontdesk"].with_user(self.resp_user).create({"name": "Forbidden"})
        with self.assertRaises(AccessError):
            visitor_a.with_user(self.resp_user).unlink()

    def test_a6_print_visitor_badge_pdf(self):
        visitor = (
            self.env["frontdesk.visitor"]
            .with_context(frontdesk_skip_notify=True)
            .create(
                {
                    "name": "Badge Guest",
                    "company": "Studio Badge Co",
                    "station_id": self.station.id,
                    "host_id": self.host_emp.id,
                }
            )
        )
        report = self.env.ref("frontdesk.frontdesk_visitor_print_badge")
        html_content, _fmt = report._render_qweb_html(report.report_name, [visitor.id])
        text = html_content.decode("utf-8", errors="replace")
        self.assertIn("Badge Guest", text)
        self.assertIn("Studio Badge Co", text)
        self.assertIn("Elena Host", text)
