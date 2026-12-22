# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHelpdeskHolidays(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.team = cls.env["helpdesk.team"].create({"name": "Holiday Aware Team"})
        cls.stage = cls.env["helpdesk.stage"].create(
            {
                "name": "Holiday New",
                "sequence": 1,
                "team_ids": [Command.set([cls.team.id])],
            }
        )
        cls.team.stage_ids = [Command.set([cls.stage.id])]
        cls.agent_a = cls._create_agent("holiday_agent_a", "Agent Away")
        cls.agent_b = cls._create_agent("holiday_agent_b", "Agent Available")
        cls.employee_a = cls.env["hr.employee"].create(
            {"name": "Employee Away", "user_id": cls.agent_a.id, "company_id": cls.company.id}
        )
        cls.env["hr.employee"].create(
            {"name": "Employee Available", "user_id": cls.agent_b.id, "company_id": cls.company.id}
        )
        cls.work_entry_type = cls.env["hr.work.entry.type"].create(
            {
                "name": "Holiday Test Leave",
                "code": "Holiday Test Leave",
                "requires_allocation": False,
                "request_unit": "day",
            }
        )
        cls.team.write(
            {
                "auto_assignment": True,
                "assign_method": "randomly",
                "member_ids": [Command.set([cls.agent_a.id, cls.agent_b.id])],
            }
        )

    @classmethod
    def _create_agent(cls, login, name):
        return cls.env["res.users"].create(
            {
                "name": name,
                "login": login,
                "email": f"{login}@example.com",
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("helpdesk.group_helpdesk_user").id,
                        ]
                    )
                ],
            }
        )

    def test_pending_leave_is_subtracted_from_working_intervals(self):
        today = fields.Date.context_today(self.env.user)
        leave = (
            self.env["hr.leave"]
            .with_context(leave_fast_create=True, skip_check_validity=True)
            .create(
                {
                    "name": "Pending holiday",
                    "employee_id": self.employee_a.id,
                    "work_entry_type_id": self.work_entry_type.id,
                    "request_date_from": today - timedelta(days=2),
                    "request_date_to": today + timedelta(days=8),
                }
            )
        )
        self.assertEqual(leave.state, "confirm")
        now = fields.Datetime.now()
        end = now + timedelta(days=7)
        intervals = self.agent_a._get_working_user_interval(now, end)
        self.assertFalse(
            [
                interval
                for interval in intervals.get(self.agent_a.id) or []
                if interval[1] > now and interval[0] < end
            ]
        )
        ticket = self.env["helpdesk.ticket"].create(
            {"name": "Assign away from time off", "team_id": self.team.id}
        )
        self.assertEqual(ticket.user_id, self.agent_b)

    def test_team_form_contains_time_off_notice(self):
        view = self.env["helpdesk.team"].get_view(view_type="form")
        self.assertIn("lightbulb", view["arch"])
        self.assertIn("time off are left out", view["arch"])
