# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import ast
import json
from datetime import date, datetime, timedelta
from pathlib import Path

from odoo import fields
from odoo.exceptions import AccessError
from odoo.modules.module import get_manifest, get_module_path
from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.tools import SQL


@tagged("post_install", "-at_install")
class TestHrRecruitmentReports(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env.company
        cls.company_b = cls.env["res.company"].create(
            {"name": "Wave D8 Reporting Subsidiary"}
        )
        cls.allowed_ctx = {
            "allowed_company_ids": [cls.company_a.id, cls.company_b.id]
        }
        env = cls.env(context=cls.allowed_ctx)
        cls.stage_qualification = env["hr.recruitment.stage"].create(
            {"name": "Qualification Call", "sequence": 10}
        )
        cls.stage_interview = env["hr.recruitment.stage"].create(
            {"name": "Technical Interview", "sequence": 20}
        )
        cls.stage_contract = env["hr.recruitment.stage"].create(
            {"name": "Contract Proposal", "sequence": 30}
        )
        cls.stage_hired = env["hr.recruitment.stage"].create(
            {"name": "Contract Signed", "sequence": 40, "hired_stage": True}
        )
        cls.job_a = env["hr.job"].create(
            {
                "name": "D8 Platform Engineer",
                "company_id": cls.company_a.id,
            }
        )
        cls.job_b = env["hr.job"].create(
            {
                "name": "D8 Subsidiary Engineer",
                "company_id": cls.company_b.id,
            }
        )
        cls.refuse_reason = env["hr.applicant.refuse.reason"].create(
            {"name": "Skill mismatch"}
        )
        cls.source = env["utm.source"].create({"name": "D8 Referral"})
        cls.medium = env["utm.medium"].create({"name": "D8 Email"})
        cls.recruiter_a = env["hr.employee"].create(
            {"name": "D8 Recruiter Alpha", "company_id": cls.company_a.id}
        )
        cls.recruiter_b = env["hr.employee"].create(
            {"name": "D8 Recruiter Beta", "company_id": cls.company_b.id}
        )
        cls.officer = cls._create_user(
            "d8_reporting_officer",
            cls.company_a,
            [
                "base.group_user",
                "hr_recruitment.group_hr_recruitment_user",
            ],
        )
        cls.plain_user = cls._create_user(
            "d8_plain_internal", cls.company_a, ["base.group_user"]
        )
        cls.officer_b = cls._create_user(
            "d8_reporting_officer_b",
            cls.company_b,
            [
                "base.group_user",
                "hr_recruitment.group_hr_recruitment_user",
            ],
        )

    @classmethod
    def _create_user(cls, login, company, group_xmlids):
        groups = [
            cls.env.ref(xmlid).id
            for xmlid in group_xmlids
        ]
        return cls.env["res.users"].with_context(no_reset_password=True).sudo().create(
            {
                "name": login,
                "login": login,
                "email": f"{login}@example.com",
                "company_id": company.id,
                "company_ids": [(6, 0, [company.id])],
                "group_ids": [(6, 0, groups)],
            }
        )

    def _make_applicant(
        self,
        name,
        job=None,
        stage=None,
        recruiter=None,
        company=None,
        **extra,
    ):
        env = self.env(context=self.allowed_ctx)
        values = {
            "partner_name": name,
            "stage_id": (stage or self.stage_qualification).id,
            "recruiter_id": (recruiter or self.recruiter_a).id,
            "company_id": company.id
            if company
            else (job.company_id.id if job else self.company_a.id),
            "source_id": self.source.id,
            "medium_id": self.medium.id,
            "email_from": "candidate@example.com",
        }
        if job:
            values["job_id"] = job.id
        values.update(extra)
        return env["hr.applicant"].create(values)

    def _set_applicant_sql(self, applicant, **values):
        self.env.flush_all()
        for column, value in values.items():
            if column == "duration_tracking":
                self.env.cr.execute(
                    "UPDATE hr_applicant SET duration_tracking = %s::jsonb "
                    "WHERE id = %s",
                    (json.dumps(value), applicant.id),
                )
            else:
                self.env.cr.execute(
                    f"UPDATE hr_applicant SET {column} = %s WHERE id = %s",
                    (value, applicant.id),
                )
        applicant.invalidate_recordset()

    def _create_meeting(self, applicant, offset):
        start = datetime(2026, 8, 10, 9, 0, 0) + timedelta(days=offset)
        end = start.replace(hour=10)
        return self.env(context=self.allowed_ctx)["calendar.event"].create(
            {
                "name": f"Interview {offset}",
                "applicant_id": applicant.id,
                "start": start,
                "stop": end,
            }
        )

    def test_01_manifest_views_actions_menus_and_acl(self):
        manifest = get_manifest("hr_recruitment_reports")
        self.assertEqual(manifest["license"], "AGPL-3")
        self.assertEqual(manifest["depends"], ["hr_recruitment", "web_cohort"])
        self.assertTrue(manifest["auto_install"])
        self.assertFalse(manifest["application"])
        module = self.env["ir.module.module"].search(
            [("name", "=", "hr_recruitment_reports")]
        )
        self.assertEqual(module.state, "installed")

        required_xmlids = [
            "recruitment_report_view_pivot",
            "recruitment_report_view_source_pivot",
            "recruitment_report_view_graph",
            "recruitment_report_source_view_graph",
            "recruitment_report_hr_recruitment_view_graph",
            "hr_recruitment_report_view_tree",
            "recruitment_report_view_search",
            "recruitment_report_team_view_graph",
            "recruitment_report_team_view_pivot",
            "recruitment_stage_report_view_list",
            "recruitment_stage_report_view_graph",
            "recruitment_stage_report_view_pivot",
            "recruitment_stage_report_view_cohort",
            "recruitment_stage_report_view_search",
            "hr_recruitment_report_inherit_kanban_view",
            "recruitment_report_action",
            "recruitment_report_job_action",
            "recruitment_report_source_action",
            "recruitment_report_source_job_action",
            "recruitment_stage_report_action",
            "recruitment_stage_report_job_action",
            "recruitment_report_team_action",
            "hr_applicant_report_source_menu",
            "hr_applicant_stage_report_menu",
            "hr_applicant_report_team_menu",
            "access_hr_recruitment_report",
            "hr_recruitment_report_multi_company",
            "access_hr_recruitment_stage_report",
            "hr_recruitment_stage_report_multi_company",
        ]
        for xmlid in required_xmlids:
            self.assertTrue(
                self.env.ref(
                    f"hr_recruitment_reports.{xmlid}",
                    raise_if_not_found=False,
                ),
                xmlid,
            )

        menu = self.env.ref("hr_recruitment.hr_applicant_report_menu")
        self.assertEqual(
            menu.action.id,
            self.env.ref("hr_recruitment_reports.recruitment_report_action").id,
        )
        self.assertEqual(menu.sequence, 1)
        self.assertEqual(menu.name, "Application Analysis")

        for xmlid in (
            "recruitment_report_action",
            "recruitment_report_source_action",
            "recruitment_stage_report_action",
            "recruitment_report_team_action",
        ):
            action = self.env.ref(f"hr_recruitment_reports.{xmlid}")
            self.assertTrue(ast.literal_eval(action.context).get("search_default_year"))
        for xmlid in (
            "recruitment_report_job_action",
            "recruitment_report_source_job_action",
            "recruitment_stage_report_job_action",
        ):
            action = self.env.ref(f"hr_recruitment_reports.{xmlid}")
            self.assertIn("search_default_year", action.context)
            self.assertIn("search_default_job_id", action.context)

        pivot = self.env.ref("hr_recruitment_reports.recruitment_report_view_pivot")
        self.assertIn('js_class="recruitment_report_pivot"', pivot.arch)
        graph = self.env.ref("hr_recruitment_reports.recruitment_report_view_graph")
        self.assertIn('js_class="recruitment_report_view_graph"', graph.arch)

        kanban = self.env.ref("hr_recruitment.view_hr_job_kanban")
        combined = kanban._get_combined_arch()
        text = combined.xpath("string()")
        self.assertIn("Analysis", text)
        self.assertIn("Source", text)
        self.assertIn("Time By Stages", text)

        inherited = self.env.ref(
            "hr_recruitment_reports.recruitment_report_hr_recruitment_view_graph"
        )
        self.assertEqual(inherited.mode, "primary")
        self.assertEqual(
            inherited.inherit_id,
            self.env.ref("hr_recruitment.hr_applicant_view_graph"),
        )

        report_model = self.env["hr.recruitment.report"]
        query_without_comma = report_model._query(SQL("1 AS d8_extra"))
        self.assertIn(", 1 AS d8_extra", query_without_comma._sql_tuple[0])
        query_with_comma = report_model._query(SQL(", 1 AS d8_extra"))
        self.assertIn(", 1 AS d8_extra", query_with_comma._sql_tuple[0])
        self.assertNotIn(", ,", query_with_comma._sql_tuple[0])

        module_path = Path(get_module_path("hr_recruitment_reports"))
        panel_template = (
            module_path
            / "static/src/components/ranking_panel/ranking_panel.xml"
        ).read_text(encoding="utf-8")
        self.assertIn('t-name="hr_recruitment_reports.RankingPanel"', panel_template)
        self.assertIn("o_ranking_list", panel_template)
        self.assertIn("o_ranking_item", panel_template)
        self.assertIn("web.assets_backend", manifest["assets"])
        self.assertIn("web.assets_backend_lazy", manifest["assets"])
        for source_path in (
            "static/src/components/ranking_panel/ranking_panel.js",
            "static/src/components/ranking_panel/ranking_panel.scss",
            "static/src/views/recruitment_report_pivot.js",
            "static/src/views/recruitment_report_graph.js",
        ):
            self.assertTrue((module_path / source_path).is_file(), source_path)

    def test_02_application_report_metrics(self):
        in_progress = self._make_applicant(
            "D8 In Progress", job=self.job_a
        )
        hired = self._make_applicant(
            "D8 Hired", job=self.job_a, stage=self.stage_hired
        )
        refused = self._make_applicant(
            "D8 Refused",
            job=self.job_a,
            refuse_reason_id=self.refuse_reason.id,
        )
        archived = self._make_applicant("D8 Archived", job=self.job_a)
        no_job = self._make_applicant("D8 No Job")

        self._set_applicant_sql(
            in_progress,
            create_date=datetime(2026, 9, 15, 8, 0, 0),
        )
        self._set_applicant_sql(
            hired,
            create_date=datetime(2026, 8, 1, 8, 0, 0),
            date_closed=datetime(2026, 8, 11, 8, 0, 0),
        )
        self._set_applicant_sql(
            refused,
            create_date=datetime(2026, 7, 1, 8, 0, 0),
            active=False,
            refuse_date=datetime(2026, 7, 20, 8, 0, 0),
            date_closed=None,
        )
        self._set_applicant_sql(
            archived,
            create_date=datetime(2026, 7, 5, 8, 0, 0),
            active=False,
            refuse_reason_id=None,
            date_closed=None,
        )
        self._create_meeting(in_progress, 1)
        self._create_meeting(in_progress, 2)
        self._create_meeting(hired, 3)
        self.env.flush_all()

        report = self.env["hr.recruitment.report"]
        rows = {
            row.id: row
            for row in report.search(
                [("id", "in", [in_progress.id, hired.id, refused.id, archived.id, no_job.id])]
            )
        }
        self.assertNotIn(no_job.id, rows)

        in_progress_row = rows[in_progress.id]
        self.assertEqual(in_progress_row.name, "D8 In Progress")
        self.assertEqual(in_progress_row.count, 1)
        self.assertEqual(in_progress_row.refused, 0)
        self.assertEqual(in_progress_row.hired, 0)
        self.assertEqual(in_progress_row.hiring_ratio, 0)
        self.assertEqual(in_progress_row.in_progress, 1)
        self.assertEqual(in_progress_row.meetings_amount, 2)
        self.assertFalse(in_progress_row.process_duration)
        self.assertEqual(in_progress_row.state, "in_progress")
        self.assertEqual(in_progress_row.recruiter_id, self.recruiter_a)
        self.assertEqual(in_progress_row.source_id, self.source)
        self.assertEqual(in_progress_row.medium_id, self.medium)
        self.assertEqual(in_progress_row.company_id, self.company_a)
        self.assertEqual(
            fields.Date.to_date(in_progress_row.create_date), date(2026, 9, 15)
        )
        self.assertFalse(in_progress_row.date_closed)

        hired_row = rows[hired.id]
        self.assertEqual(hired_row.count, 1)
        self.assertEqual(hired_row.refused, 0)
        self.assertEqual(hired_row.hired, 1)
        self.assertEqual(hired_row.hiring_ratio, 100)
        self.assertEqual(hired_row.in_progress, 0)
        self.assertEqual(hired_row.process_duration, 10)
        self.assertEqual(hired_row.meetings_amount, 1)
        self.assertEqual(hired_row.state, "is_hired")
        self.assertEqual(
            fields.Date.to_date(hired_row.date_closed), date(2026, 8, 11)
        )

        refused_row = rows[refused.id]
        self.assertEqual(refused_row.count, 1)
        self.assertEqual(refused_row.refused, 1)
        self.assertEqual(refused_row.hired, 0)
        self.assertEqual(refused_row.hiring_ratio, 0)
        self.assertEqual(refused_row.in_progress, 0)
        self.assertEqual(refused_row.meetings_amount, 0)
        self.assertEqual(refused_row.state, "refused")

        archived_row = rows[archived.id]
        self.assertEqual(archived_row.count, 0)
        self.assertEqual(archived_row.refused, 0)
        self.assertEqual(archived_row.hired, 0)
        self.assertEqual(archived_row.hiring_ratio, 0)
        self.assertEqual(archived_row.in_progress, 0)
        self.assertEqual(archived_row.meetings_amount, 0)
        self.assertEqual(archived_row.state, "refused")

        action = in_progress_row.action_open_applicant()
        self.assertEqual(action["res_model"], "hr.applicant")
        self.assertEqual(action["res_id"], in_progress.id)
        self.assertEqual(action["view_mode"], "form")

    def test_03_stage_velocity_and_cohort(self):
        applicant = self._make_applicant("D8 Velocity", job=self.job_a)
        now_string = fields.Datetime.to_string(fields.Datetime.now())
        self._set_applicant_sql(
            applicant,
            create_date=datetime(2026, 5, 1, 0, 0, 0),
            duration_tracking={
                str(self.stage_qualification.id): 2 * 24 * 60,
                str(self.stage_interview.id): 3 * 24 * 60,
                str(self.stage_contract.id): 24 * 60,
                "s": self.stage_contract.id,
                "d": now_string,
            },
        )
        self.env.flush_all()

        stage_report = self.env["hr.recruitment.stage.report"]
        rows = stage_report.search(
            [("applicant_id", "=", applicant.id)],
            order="date_begin, stage_id",
        )
        velocity_row_count = len(rows)
        self.assertEqual(velocity_row_count, 3)
        expected = {
            self.stage_qualification: (2.0, date(2026, 5, 1), date(2026, 5, 3)),
            self.stage_interview: (3.0, date(2026, 5, 3), date(2026, 5, 6)),
            self.stage_contract: (1.0, date(2026, 5, 6), date(2026, 5, 7)),
        }
        for row in rows:
            days, begin, end = expected[row.stage_id]
            self.assertEqual(row.applicant_id, applicant)
            self.assertEqual(row.name, "D8 Velocity")
            self.assertEqual(row.job_id, self.job_a)
            self.assertEqual(row.company_id, self.company_a)
            self.assertEqual(row.state, "in_progress")
            self.assertAlmostEqual(row.days_in_stage, days, places=2)
            self.assertEqual(fields.Date.to_date(row.date_begin), begin)
            self.assertEqual(fields.Date.to_date(row.date_end), end)

        hired_applicant = self._make_applicant(
            "D8 Velocity Hired", job=self.job_a, stage=self.stage_qualification
        )
        self._set_applicant_sql(
            hired_applicant,
            create_date=datetime(2026, 6, 1, 0, 0, 0),
            date_closed=datetime(2026, 6, 2, 0, 0, 0),
            duration_tracking={
                str(self.stage_qualification.id): 24 * 60,
                str(self.stage_hired.id): 5 * 24 * 60,
                "s": self.stage_hired.id,
                "d": now_string,
            },
        )
        self.env.flush_all()
        hired_rows = stage_report.search(
            [("applicant_id", "=", hired_applicant.id)]
        )
        self.assertEqual(len(hired_rows), 1)
        self.assertEqual(hired_rows.stage_id, self.stage_qualification)
        self.assertEqual(hired_rows.state, "is_hired")
        self.assertAlmostEqual(hired_rows.days_in_stage, 1.0, places=2)

        refused_applicant = self._make_applicant(
            "D8 Velocity Refused",
            job=self.job_a,
            refuse_reason_id=self.refuse_reason.id,
        )
        self._set_applicant_sql(
            refused_applicant,
            create_date=datetime(2026, 6, 1, 0, 0, 0),
            refuse_date=datetime(2026, 6, 5, 0, 0, 0),
            active=False,
            duration_tracking={
                str(self.stage_qualification.id): 2 * 24 * 60,
                str(self.stage_interview.id): 3 * 24 * 60,
                "s": self.stage_interview.id,
                "d": now_string,
            },
        )
        archived_applicant = self._make_applicant(
            "D8 Velocity Archived", job=self.job_a
        )
        self._set_applicant_sql(
            archived_applicant,
            create_date=datetime(2026, 6, 1, 0, 0, 0),
            active=False,
            refuse_reason_id=None,
            duration_tracking={
                str(self.stage_qualification.id): 2 * 24 * 60,
                "s": self.stage_qualification.id,
                "d": now_string,
            },
        )
        self.env.flush_all()

        refused_rows = stage_report.search(
            [("applicant_id", "=", refused_applicant.id)],
            order="date_begin, stage_id",
        )
        self.assertEqual(len(refused_rows), 2)
        self.assertEqual(refused_rows.mapped("state"), ["refused", "refused"])
        days_by_stage = {
            row.stage_id: row.days_in_stage for row in refused_rows
        }
        self.assertAlmostEqual(days_by_stage[self.stage_qualification], 2.0, places=0)
        self.assertAlmostEqual(days_by_stage[self.stage_interview], 1.0, places=0)

        archived_rows = stage_report.search(
            [("applicant_id", "=", archived_applicant.id)]
        )
        self.assertEqual(len(archived_rows), 1)
        self.assertEqual(archived_rows.state, "archived")

        cohort = stage_report.get_cohort_data(
            date_start="date_begin",
            date_stop="date_end",
            measure="__count",
            interval="week",
            domain=[("applicant_id", "=", applicant.id)],
            mode="churn",
            timeline="forward",
        )
        self.assertIn("rows", cohort)
        self.assertTrue(cohort["rows"])

    def test_04_leaderboard_scope_and_top_three(self):
        recruiters = []
        for index in range(4):
            employee = self.env(context=self.allowed_ctx)["hr.employee"].create(
                {
                    "name": f"D8 Leader {index}",
                    "company_id": self.company_a.id,
                }
            )
            recruiters.append(employee)
        for recruiter, count in zip(recruiters, (4, 3, 2, 1), strict=True):
            for index in range(count):
                self._make_applicant(
                    f"D8 Leader Applicant {recruiter.id}-{index}",
                    job=self.job_a,
                    recruiter=recruiter,
                    company=self.company_a,
                )
        for index in range(5):
            self._make_applicant(
                f"D8 Subsidiary Applicant {index}",
                job=self.job_b,
                recruiter=self.recruiter_b,
                company=self.company_b,
            )
        applicant_no_job = self._make_applicant(
            "D8 Leader Without Job", recruiter=recruiters[0]
        )
        self.assertTrue(applicant_no_job)
        self.env.flush_all()

        report = self.env["hr.recruitment.report"].with_user(
            self.officer
        ).with_context(allowed_company_ids=[self.company_a.id])
        leaderboard = report.get_leaderboard()
        self.assertEqual(
            set(leaderboard),
            {
                "Total applicants",
                "Total Meetings",
                "Total Hired",
                "Hiring ratio",
            },
        )
        applicants = leaderboard["Total applicants"]
        self.assertEqual(len(applicants), 3)
        self.assertEqual([entry["value"] for entry in applicants], [4, 3, 2])
        self.assertEqual(
            [entry["recruiter_id"] for entry in applicants],
            [recruiters[0].id, recruiters[1].id, recruiters[2].id],
        )
        self.assertNotIn(
            self.recruiter_b.id,
            [entry["recruiter_id"] for entry in applicants],
        )
        for entries in leaderboard.values():
            self.assertLessEqual(len(entries), 3)

    def test_05_multi_company_and_rbac(self):
        applicant_a = self._make_applicant(
            "D8 Scoped A", job=self.job_a, company=self.company_a
        )
        applicant_b = self._make_applicant(
            "D8 Scoped B", job=self.job_b, company=self.company_b
        )
        self._set_applicant_sql(
            applicant_a,
            create_date=datetime(2026, 9, 1, 8, 0, 0),
            duration_tracking={
                str(self.stage_qualification.id): 24 * 60,
                "s": self.stage_qualification.id,
                "d": fields.Datetime.to_string(fields.Datetime.now()),
            },
        )
        self._set_applicant_sql(
            applicant_b,
            create_date=datetime(2026, 9, 1, 8, 0, 0),
            duration_tracking={
                str(self.stage_qualification.id): 24 * 60,
                "s": self.stage_qualification.id,
                "d": fields.Datetime.to_string(fields.Datetime.now()),
            },
        )
        self.env.flush_all()

        report_a = self.env["hr.recruitment.report"].with_user(
            self.officer
        ).with_context(allowed_company_ids=[self.company_a.id])
        report_rows = report_a.search(
            [("id", "in", [applicant_a.id, applicant_b.id])]
        )
        self.assertEqual(report_rows.ids, [applicant_a.id])

        report_b = self.env["hr.recruitment.report"].with_user(
            self.officer_b
        ).with_context(allowed_company_ids=[self.company_b.id])
        report_rows_b = report_b.search(
            [("id", "in", [applicant_a.id, applicant_b.id])]
        )
        self.assertEqual(report_rows_b.ids, [applicant_b.id])

        stage_rows = self.env["hr.recruitment.stage.report"].with_user(
            self.officer
        ).with_context(allowed_company_ids=[self.company_a.id]).search(
            [("applicant_id", "in", [applicant_a.id, applicant_b.id])]
        )
        self.assertTrue(stage_rows)
        self.assertTrue(
            all(row.company_id == self.company_a for row in stage_rows)
        )

        with self.assertRaises(AccessError):
            self.env["hr.recruitment.report"].with_user(
                self.plain_user
            ).with_context(allowed_company_ids=[self.company_a.id]).search([])
        with self.assertRaises(AccessError):
            self.env["hr.recruitment.stage.report"].with_user(
                self.plain_user
            ).with_context(allowed_company_ids=[self.company_a.id]).search([])
