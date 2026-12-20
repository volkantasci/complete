# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from .test_esg_core import EsgCaseBase


@tagged("post_install", "-at_install")
class TestEsgWorkflows(EsgCaseBase):
    @classmethod
    def _metric(cls, code_xmlid, **extra):
        vals = {
            "name": extra.pop("name", f"Metric {code_xmlid}"),
            "esrs_id": cls.co_env.ref(code_xmlid).id,
            "type": extra.pop("type", "negative_impact"),
            "status": extra.pop("status", "actual"),
            "company_id": cls.company.id,
        }
        vals.update(extra)
        return cls.co_env["esg.metric"].create(vals)

    def test_01_materiality_priority_scores_and_actions(self):
        metric = self._metric(
            "esg.esg_esrs_e1_1",
            scale_value=4,
            scope_value=4,
            remediability_value=4,
            financial_impacts_value=2,
        )
        self.assertAlmostEqual(metric.impact_severity_score, 4.0, places=2)
        self.assertAlmostEqual(metric.financial_severity_score, 2.0, places=2)
        self.assertEqual(metric.materiality_type, "impact")
        self.assertEqual(metric.priority, "1")
        metric.write({"financial_impacts_value": 4, "gap_analysis": "missing"})
        self.assertEqual(metric.materiality_type, "double")
        self.assertEqual(metric.priority, "3")
        metric.write({"gap_analysis": "available"})
        self.assertEqual(metric.priority, "2")
        metric.write(
            {
                "type": "positive_impact",
                "remediability_value": 0,
                "scale_value": 5,
                "scope_value": 5,
                "financial_impacts_value": 1,
                "likelihood_value": 5,
                "status": "potential",
            }
        )
        self.assertAlmostEqual(metric.impact_severity_score, 5.0, places=2)
        self.assertAlmostEqual(metric.financial_severity_score, 3.0, places=2)
        self.assertEqual(metric.materiality_type, "double")
        metric.write({"stakeholder_impact_severity_score": 1.5})
        self.assertTrue(metric.has_significant_impact_score_gap)
        self.assertTrue(metric.score_gap_warning_message)
        self.assertTrue(metric.is_stakeholder_impact_score_manually_edited)
        metric.write({"stakeholder_impact_severity_score": 4.5})
        self.assertFalse(metric.has_significant_impact_score_gap)
        self.assertFalse(metric.score_gap_warning_message)

        action_increase = self.co_env["esg.action"].create(
            {
                "name": "Increase renewable share",
                "metric_id": metric.id,
                "company_id": self.company.id,
                "baseline_value": 10.0,
                "target_value": 20.0,
            }
        )
        self.assertTrue(action_increase.has_target)
        self.assertFalse(action_increase.is_reached)
        self.co_env["esg.action.value.history"].create(
            {"action_id": action_increase.id, "date": date(2026, 3, 1), "value": 15.0}
        )
        self.assertAlmostEqual(action_increase.current_value, 15.0, places=2)
        self.assertFalse(action_increase.is_reached)
        self.co_env["esg.action.value.history"].create(
            {"action_id": action_increase.id, "date": date(2026, 6, 1), "value": 22.0}
        )
        self.assertTrue(action_increase.is_reached)
        action_reduce = self.co_env["esg.action"].create(
            {
                "name": "Reduce fleet emissions",
                "metric_id": metric.id,
                "company_id": self.company.id,
                "baseline_value": 100.0,
                "target_value": 50.0,
            }
        )
        self.assertFalse(action_reduce.is_reached)
        self.co_env["esg.action.value.history"].create(
            {"action_id": action_reduce.id, "date": date(2026, 4, 1), "value": 45.0}
        )
        self.assertTrue(action_reduce.is_reached)
        empty_action = self.co_env["esg.action"].create(
            {"name": "No target action", "company_id": self.company.id}
        )
        self.assertFalse(empty_action.has_target)
        found = self.co_env["esg.action"].search([("has_target", "=", True)])
        self.assertIn(action_increase, found)
        self.assertNotIn(empty_action, found)

    def test_02_stakeholder_review_survey_and_gap_warning(self):
        metric = self._metric(
            "esg.esg_esrs_e1_2",
            name="Climate target metric",
            scale_value=5,
            scope_value=5,
            remediability_value=5,
        )
        partner = self.co_env["res.partner"].create(
            {"name": "Reviewer One", "email": "reviewer1@example.com"}
        )
        wizard = self.co_env["esg.metric.ask.feedback"].create(
            {
                "metric_ids": [Command.set([metric.id])],
                "partner_ids": [Command.set([partner.id])],
                "deadline": date(2026, 12, 31),
            }
        )
        wizard.with_user(self.co_env.ref("base.user_admin")).action_send()
        links = self.co_env["esg.metric.to.survey.question"].search(
            [("metric_id", "=", metric.id)]
        )
        self.assertEqual(len(links), 2)
        self.assertEqual(set(links.mapped("metric_score_type")), {"impact", "financial"})
        survey = links[:1].question_id.survey_id
        self.assertTrue(survey.user_input_ids)
        user_input = survey.user_input_ids.filtered(lambda ui: ui.partner_id == partner)[:1]
        self.assertTrue(user_input)
        self.assertTrue(user_input.access_token)
        impact_links = links.filtered(lambda link: link.metric_score_type == "impact")
        impact_question = impact_links.question_id
        self.co_env["survey.user_input.line"].create(
            {
                "user_input_id": user_input.id,
                "question_id": impact_question.id,
                "answer_type": "scale",
                "value_scale": 2,
            }
        )
        user_input.write({"state": "done"})
        metric.invalidate_recordset()
        self.assertAlmostEqual(metric.stakeholder_impact_severity_score, 2.0, places=2)
        self.assertTrue(metric.has_significant_impact_score_gap)
        self.assertTrue(metric.score_gap_warning_message)
        self.assertGreaterEqual(metric.survey_answer_count, 1)
        self.assertGreaterEqual(metric.survey_answer_done_count, 1)

        manager_without_survey = self._make_user(
            "esg_no_survey", ["base.group_user", "esg.esg_group_manager"]
        )
        with self.assertRaises(UserError):
            metric.with_user(manager_without_survey).action_ask_stakeholder_review()

    def test_03_esg_report_knowledge_tree_materiality_and_placeholders(self):
        responsible = self._make_user(
            "esg_report_responsible",
            ["base.group_user", "esg.esg_group_user", "esg.esg_group_manager"],
        )
        vsme = self.co_env["esg.report"].create(
            {
                "title": "2026 VSME Basic Report",
                "report_type": "vsme_basic",
                "company_id": self.company.id,
                "responsible_user_ids": [Command.set([responsible.id])],
                "base_year": 2025,
            }
        )
        article = vsme.knowledge_article_id
        self.assertEqual(article.name, vsme.title)
        self.assertEqual(article.internal_permission, "none")
        child_names = set(article.child_ids.mapped("name"))
        self.assertIn("General Information", child_names)
        self.assertNotIn("Comprehensive Annex", child_names)
        self.assertIn(responsible.partner_id, article.article_member_ids.mapped("partner_id"))
        advanced = self.co_env["esg.report"].create(
            {
                "title": "2026 VSME Comprehensive Report",
                "report_type": "vsme_advanced",
                "company_id": self.company.id,
            }
        )
        self.assertIn(
            "Comprehensive Annex",
            set(advanced.knowledge_article_id.child_ids.mapped("name")),
        )
        self.assertGreater(
            len(advanced.knowledge_article_id.child_ids), len(article.child_ids)
        )
        with self.assertRaises(ValidationError):
            self.co_env["esg.report"].create(
                {
                    "title": "Bad base year",
                    "report_type": "vsme_basic",
                    "company_id": self.company.id,
                    "base_year": 999,
                }
            )

        material_metric = self._metric(
            "esg.esg_esrs_e1_1",
            scale_value=5,
            scope_value=5,
            remediability_value=5,
        )
        non_material_metric = self._metric(
            "esg.esg_esrs_e2_1",
            scale_value=1,
            scope_value=1,
            remediability_value=1,
            financial_impacts_value=1,
        )
        self.assertEqual(material_metric.materiality_type, "impact")
        self.assertEqual(non_material_metric.materiality_type, "non_material")
        csrd = self.co_env["esg.report"].create(
            {
                "title": "2026 CSRD Statement",
                "report_type": "csrd",
                "company_id": self.company.id,
                "responsible_user_ids": [Command.set([responsible.id])],
            }
        )
        with self.assertRaises(UserError):
            vsme.action_update_materiality()
        csrd.action_update_materiality()
        environment = csrd.knowledge_article_id.child_ids.filtered(
            lambda child: child.name == "Environment"
        )
        self.assertIn('data-esg-section="E1"', environment.body)
        self.assertIn('data-esg-material="true"', environment.body)
        self.assertIn('data-esg-material="false"', environment.body)
        csrd.action_set_to_done()
        self.assertEqual(csrd.status, "done")
        csrd.action_set_to_draft()
        self.assertEqual(csrd.status, "draft")
        data = csrd._get_knowledge_report_data()
        self.assertEqual(data["company_name"], self.company.name)
        rendered = csrd._substitute_placeholders(
            "<p>{{ company_name }} - {{ unknown_placeholder }}</p>", data
        )
        self.assertIn(self.company.name, rendered)
        self.assertNotIn("{{", rendered)
        self.assertEqual(
            csrd.action_esg_report_pdf()["url"],
            f"/esg/article/{csrd.knowledge_article_id.id}/esg_report",
        )
        self.assertEqual(
            csrd.knowledge_article_id.action_export_esg_report_to_pdf()["url"],
            f"/esg/article/{csrd.knowledge_article_id.id}/esg_report",
        )
        orphan = self.env["knowledge.article"].create(
            {"name": "Orphan Article", "internal_permission": "write"}
        )
        with self.assertRaises(ValidationError):
            orphan.action_export_esg_report_to_pdf()

    def test_04_settings_security_and_multicompany(self):
        settings = self.co_env["res.config.settings"].create(
            {"esg_main_company_id": self.company.id, "group_esg_csrd_reporting": True}
        )
        fiscal = self.company.compute_fiscalyear_dates(date.today())
        self.assertEqual(settings.esg_fiscal_year_date_from, fiscal["date_from"])
        self.assertEqual(settings.esg_fiscal_year_date_to, fiscal["date_to"])
        settings.execute()
        self.assertTrue(self.env.user.has_group("esg.group_esg_csrd_reporting"))

        esg_user = self._make_user("esg_plain_user", ["base.group_user", "esg.esg_group_user"])
        factor = self._factor("User Read Factor", "esg.esg_emission_source_direct_1", 1.0)
        self.assertEqual(factor.with_user(esg_user).name, "User Read Factor")
        other = self._emission_for(factor, 1)
        created_other = self.co_env["esg.other.emission"].with_user(esg_user).create(
            {
                "name": "User other emission",
                "company_id": self.company.id,
                "date": date(2026, 6, 15),
                "esg_emission_factor_id": factor.id,
                "quantity": 1,
            }
        )
        self.assertTrue(created_other.id)
        with self.assertRaises(AccessError):
            self.co_env["esg.emission.factor"].with_user(esg_user).create(
                {"name": "Forbidden Factor", "source_id": factor.source_id.id}
            )
        metric = self._metric(
            "esg.esg_esrs_e1_1", scale_value=4, scope_value=4, remediability_value=4
        )
        with self.assertRaises(AccessError):
            metric.with_user(esg_user).read(["name"])
        report = self.co_env["esg.report"].create(
            {"title": "Access report", "report_type": "vsme_basic", "company_id": self.company.id}
        )
        with self.assertRaises(AccessError):
            report.with_user(esg_user).read(["title"])

        company_b = self.env["res.company"].create(
            {"name": "Second ESG Company", "currency_id": self.usd.id}
        )
        self.env["account.chart.template"].try_loading(
            "generic_coa", company=company_b, install_demo=False
        )
        other_b = self.co_env["esg.other.emission"].create(
            {
                "name": "Company B emission",
                "company_id": company_b.id,
                "date": date(2026, 6, 15),
                "esg_emission_factor_id": factor.id,
                "quantity": 1,
            }
        )
        visible = (
            self.co_env["esg.other.emission"]
            .with_user(esg_user)
            .with_context(allowed_company_ids=[self.company.id])
            .search([("id", "in", [other.id, other_b.id])])
        )
        self.assertIn(other, visible)
        self.assertNotIn(other_b, visible)
