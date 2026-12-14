# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHrAppraisalSkills(TransactionCase):
    def test_appraisal_skills_lifecycle_goals_and_evolution_report(self):
        today = fields.Date.context_today(self)
        past = today - timedelta(days=30)

        stype_eng = self.env["hr.skill.type"].create({"name": "Engineering E4"})
        lvl_50 = self.env["hr.skill.level"].create(
            {"name": "Intermediate E4", "level_progress": 50, "skill_type_id": stype_eng.id}
        )
        lvl_75 = self.env["hr.skill.level"].create(
            {"name": "Senior E4", "level_progress": 75, "skill_type_id": stype_eng.id}
        )
        lvl_100 = self.env["hr.skill.level"].create(
            {"name": "Staff E4", "level_progress": 100, "skill_type_id": stype_eng.id}
        )
        sk_py = self.env["hr.skill"].create({"name": "Python E4", "skill_type_id": stype_eng.id})
        sk_sql = self.env["hr.skill"].create(
            {"name": "PostgreSQL E4", "skill_type_id": stype_eng.id}
        )
        sk_arch = self.env["hr.skill"].create(
            {"name": "Distributed Systems E4", "skill_type_id": stype_eng.id}
        )
        sk_old = self.env["hr.skill"].create(
            {"name": "Legacy Perl E4", "skill_type_id": stype_eng.id}
        )

        stype_other = self.env["hr.skill.type"].create({"name": "Languages E4"})
        lvl_other = self.env["hr.skill.level"].create(
            {"name": "Fluent E4", "level_progress": 100, "skill_type_id": stype_other.id}
        )

        target_job = self.env["hr.job"].create({"name": "Staff Platform Engineer E4"})
        self.env["hr.job.skill"].create(
            [
                {
                    "job_id": target_job.id,
                    "skill_type_id": stype_eng.id,
                    "skill_id": sk_py.id,
                    "skill_level_id": lvl_75.id,
                },
                {
                    "job_id": target_job.id,
                    "skill_type_id": stype_eng.id,
                    "skill_id": sk_sql.id,
                    "skill_level_id": lvl_75.id,
                },
                {
                    "job_id": target_job.id,
                    "skill_type_id": stype_eng.id,
                    "skill_id": sk_arch.id,
                    "skill_level_id": lvl_100.id,
                },
            ]
        )

        emp = self.env["hr.employee"].create({"name": "Devon Brooks E4"})
        self.env["hr.employee.skill"].create(
            [
                {
                    "employee_id": emp.id,
                    "skill_type_id": stype_eng.id,
                    "skill_id": sk_py.id,
                    "skill_level_id": lvl_75.id,
                    "valid_from": past,
                },
                {
                    "employee_id": emp.id,
                    "skill_type_id": stype_eng.id,
                    "skill_id": sk_sql.id,
                    "skill_level_id": lvl_50.id,
                    "valid_from": past,
                },
                {
                    "employee_id": emp.id,
                    "skill_type_id": stype_eng.id,
                    "skill_id": sk_old.id,
                    "skill_level_id": lvl_50.id,
                    "valid_from": past,
                },
            ]
        )

        # Active goal linked to Python skill
        goal = self.env["hr.appraisal.goal"].create(
            {
                "name": "Ship async worker refactor",
                "employee_ids": [Command.set([emp.id])],
                "progression": "000",
                "goal_skill_ids": [
                    Command.create(
                        {
                            "skill_type_id": stype_eng.id,
                            "skill_id": sk_py.id,
                            "skill_level_id": lvl_100.id,
                        }
                    )
                ],
            }
        )
        # Goal template targeting PostgreSQL at Senior (75% > employee's 50%)
        goal_tpl = (
            self.env["hr.appraisal.goal"]
            .with_context(goal_is_template=True)
            .create(
                {
                    "name": "Master PostgreSQL Query Tuning",
                    "employee_ids": [Command.clear()],
                    "usual_duration_month": 3,
                    "goal_skill_ids": [
                        Command.create(
                            {
                                "skill_type_id": stype_eng.id,
                                "skill_id": sk_sql.id,
                                "skill_level_id": lvl_75.id,
                            }
                        )
                    ],
                }
            )
        )

        appraisal = self.env["hr.appraisal"].create(
            {"employee_id": emp.id, "date_close": today + timedelta(days=14)}
        )
        appraisal.action_confirm()
        self.assertEqual(
            set(appraisal.appraisal_skill_ids.mapped("skill_id").ids),
            {sk_py.id, sk_sql.id, sk_old.id},
        )
        row_sql = appraisal.appraisal_skill_ids.filtered(lambda r: r.skill_id == sk_sql)
        self.assertEqual(row_sql.previous_skill_level_id, lvl_50)
        self.assertEqual(row_sql.number_of_recommended_goals, 1)

        # Target job appends unrated gap line for Distributed Systems and computes targets
        appraisal.write({"target_job_id": target_job.id})
        row_arch = appraisal.appraisal_skill_ids.filtered(lambda r: r.skill_id == sk_arch)
        self.assertTrue(row_arch)
        self.assertFalse(row_arch.skill_level_id)
        self.assertAlmostEqual(row_arch.target_job_skill_progress, 1.0)
        row_py = appraisal.appraisal_skill_ids.filtered(lambda r: r.skill_id == sk_py)
        self.assertAlmostEqual(row_py.target_job_skill_progress, 0.75)
        self.assertEqual(row_py.goal_ids, goal)
        self.assertEqual(row_py.goals_completion_percentage, 0.0)
        goal.action_confirm()
        self.assertEqual(row_py.goals_completion_percentage, 100.0)

        # Cloning recommended goal template carries expected skills and clears recommendation
        new_ids = goal_tpl.generate_goals([emp.id])
        cloned = self.env["hr.appraisal.goal"].browse(new_ids)
        self.assertEqual(cloned.goal_skill_ids.mapped("skill_id"), sk_sql)
        row_sql.invalidate_recordset(["number_of_recommended_goals"])
        self.assertEqual(row_sql.number_of_recommended_goals, 0)

        # Mismatched skill level type raises ValidationError
        with self.assertRaises(ValidationError):
            row_sql.write({"skill_level_id": lvl_other.id})

        # Update PostgreSQL -> 75%, rate Distributed Systems -> 75%, remove Legacy Perl
        row_sql.write({"skill_level_id": lvl_75.id, "justification": "Optimized top slow queries"})
        row_arch.write({"skill_level_id": lvl_75.id, "justification": "Led service split"})
        appraisal.appraisal_skill_ids.filtered(lambda r: r.skill_id == sk_old).unlink()

        msg_before = len(appraisal.message_ids)
        appraisal.action_done()
        self.assertGreater(len(appraisal.message_ids), msg_before)
        emp.invalidate_recordset(["employee_skill_ids", "current_employee_skill_ids"])
        current_map = {s.skill_id.id: s.skill_level_id.id for s in emp.current_employee_skill_ids}
        self.assertEqual(current_map.get(sk_py.id), lvl_75.id)
        self.assertEqual(current_map.get(sk_sql.id), lvl_75.id)
        self.assertEqual(current_map.get(sk_arch.id), lvl_75.id)
        self.assertNotIn(sk_old.id, current_map)

        # SQL Skills Evolution report aggregates across companies respecting company scope
        rows_today = self.env["hr.appraisal.skill.evolution.report"].search(
            [("employee_id", "=", emp.id), ("date", "=", today)]
        )
        self.assertEqual(len(rows_today), 3)
        self.assertEqual(sum(rows_today.mapped("level_progress_count")), 3)
        other_comp = self.env["res.company"].create({"name": "Isolated Co E4"})
        hr_other = self.env["res.users"].create(
            {
                "name": "Other HR E4",
                "login": "other_hr_skills_e4",
                "email": "other_hr_skills_e4@example.com",
                "company_id": other_comp.id,
                "company_ids": [Command.set([other_comp.id])],
                "group_ids": [Command.set([self.env.ref("hr.group_hr_user").id])],
            }
        )
        self.assertFalse(
            self.env["hr.appraisal.skill.evolution.report"]
            .with_user(hr_other)
            .search([("employee_id", "=", emp.id)])
        )

    def test_goal_form_view_uses_valid_owl_invisible_expression(self):
        """Regression: Odoo 20 Owl rejects len() in view expressions, which broke
        TestHrAppraisalUI.test_appraisal_views_render_without_js_errors. The goal
        form must use 'not current_goal_skill_ids' and compile cleanly."""
        inherit_view = self.env.ref(
            "hr_appraisal_skills.hr_appraisal_goal_view_form_inherit_skills"
        )
        self.assertIn("not current_goal_skill_ids", inherit_view.arch)
        self.assertNotIn("len(", inherit_view.arch)

        view_info = self.env["hr.appraisal.goal"].get_view(view_type="form")
        self.assertIn("not current_goal_skill_ids", view_info["arch"])
        self.assertNotIn("len(", view_info["arch"])
