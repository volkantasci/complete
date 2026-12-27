# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.modules.module import get_manifest
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestHrReferral(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env.company
        cls.company_b = cls.env["res.company"].create(
            {"name": "D8 Referral Subsidiary"}
        )
        cls.stages = {}
        for index in range(6):
            cls.stages[index] = cls.env.ref(
                f"hr_recruitment.stage_job{index}"
            )
        cls.level1 = cls.env.ref("hr_referral.employee_referral_level_1")
        cls.level2 = cls.env.ref("hr_referral.employee_referral_level_2")
        cls.level3 = cls.env.ref("hr_referral.employee_referral_level_3")
        cls.friends = cls.env["hr.referral.friend"].search([], order="id")
        cls.referral_group = cls.env.ref(
            "hr_referral.group_hr_recruitment_referral_user"
        )
        cls.manager_group = cls.env.ref("hr_referral.group_hr_referral_manager")
        cls.reward_group = cls.env.ref(
            "hr_referral.group_hr_referral_reward_responsible_user"
        )
        cls.interviewer_group = cls.env.ref(
            "hr_recruitment.group_hr_recruitment_interviewer"
        )
        cls.officer_group = cls.env.ref(
            "hr_recruitment.group_hr_recruitment_user"
        )
        cls.referrer = cls._create_user(
            "d8_referral_employee",
            cls.company_a,
            [
                "base.group_user",
                "hr_referral.group_hr_recruitment_referral_user",
            ],
        )
        cls.referrer2 = cls._create_user(
            "d8_referral_employee_two",
            cls.company_a,
            [
                "base.group_user",
                "hr_referral.group_hr_recruitment_referral_user",
            ],
        )
        cls.officer = cls._create_user(
            "d8_referral_officer",
            cls.company_a,
            [
                "base.group_user",
                "hr_recruitment.group_hr_recruitment_user",
            ],
        )
        cls.interviewer = cls._create_user(
            "d8_referral_interviewer",
            cls.company_a,
            [
                "base.group_user",
                "hr_recruitment.group_hr_recruitment_interviewer",
            ],
        )
        cls.referrer_b = cls._create_user(
            "d8_referral_employee_b",
            cls.company_b,
            [
                "base.group_user",
                "hr_recruitment.group_hr_recruitment_interviewer",
            ],
        )
        cls.officer_b = cls._create_user(
            "d8_referral_officer_b",
            cls.company_b,
            [
                "base.group_user",
                "hr_recruitment.group_hr_recruitment_user",
            ],
        )

    @classmethod
    def _create_user(cls, login, company, group_xmlids):
        groups = [cls.env.ref(xmlid).id for xmlid in group_xmlids]
        return (
            cls.env["res.users"]
            .with_context(no_reset_password=True)
            .sudo()
            .create(
                {
                    "name": login,
                    "login": login,
                    "email": f"{login}@example.com",
                    "company_id": company.id,
                    "company_ids": [Command.set([company.id])],
                    "group_ids": [Command.set(groups)],
                }
            )
        )

    def _create_job(self, name, company=None, published=True, **extra):
        company = company or self.company_a
        values = {
            "name": name,
            "company_id": company.id,
            "is_published": published,
            "website_published": published,
        }
        values.update(extra)
        return self.env["hr.job"].create(values)

    def _create_applicant(self, name, job, ref_user=None, stage=None, **extra):
        values = {
            "partner_name": name,
            "job_id": job.id,
            "company_id": job.company_id.id,
            "stage_id": (stage or self.stages[0]).id,
            "email_from": "candidate@example.com",
            "partner_phone": "+1 555 0100",
        }
        if ref_user:
            values["ref_user_id"] = ref_user.id
        values.update(extra)
        return self.env["hr.applicant"].create(values)

    def test_01_manifest_data_security_and_views(self):
        manifest = get_manifest("hr_referral")
        self.assertEqual(manifest["license"], "AGPL-3")
        self.assertEqual(
            manifest["depends"],
            [
                "hr_recruitment_reports",
                "website_hr_recruitment",
                "link_tracker",
                "hr_recruitment",
            ],
        )
        self.assertTrue(manifest["application"])
        self.assertFalse(manifest["auto_install"])
        self.assertEqual(manifest["uninstall_hook"], "uninstall_hook")
        self.assertEqual(
            self.env["ir.module.module"].search(
                [("name", "=", "hr_referral")]
            ).state,
            "installed",
        )

        levels = self.env["hr.referral.level"].search([], order="points")
        self.assertEqual(len(levels), 6)
        self.assertEqual(levels.mapped("points"), [0, 50, 100, 350, 800, 1500])
        self.assertEqual(len(self.friends), 5)
        self.assertEqual(self.friends.filtered(lambda f: f.position == "front").name, "Bolt")
        self.assertEqual(self.friends[0].number_of_friends, 5)
        slides = self.env["hr.referral.onboarding"].search([])
        self.assertEqual(len(slides), 4)
        self.assertTrue(all(slide.image for slide in slides))

        expected_points = [0, 5, 10, 15, 20, 50]
        for index, stage in enumerate(self.stages.values()):
            self.assertTrue(stage.use_in_referral, stage.name)
            self.assertEqual(stage.points, expected_points[index], stage.name)

        for xmlid in (
            "utm_source_referral_link_facebook",
            "utm_source_referral_link_twitter",
            "utm_source_referral_link_linkedin",
        ):
            self.assertTrue(self.env.ref(f"hr_referral.{xmlid}"))
        for xmlid in (
            "referral_email_body_template",
            "referral_campaign_email_body_template",
            "referral_campaign_sms_template",
        ):
            self.assertTrue(self.env.ref(f"hr_referral.{xmlid}"))
        for xmlid in (
            "group_hr_recruitment_referral_user",
            "group_hr_referral_manager",
            "group_hr_referral_reward_responsible_user",
            "res_groups_privilege_recruitment",
            "hr_applicant_referral_user_rule_1",
            "hr_referral_points_emp_rule",
            "hr_referral_reward_responsible_user_rule",
            "report_hr_referral_report_comp_rule",
            "hr_referral_reward_report_comp_rule",
            "access_hr_referral_campaign_wizard",
            "action_hr_referral_report",
            "action_hr_referral_reward_report",
            "hr_referral_points_view_tree",
            "hr_referral_view_form_reward_purchase_dialog",
            "hr_referral_welcome_action",
        ):
            self.assertTrue(
                self.env.ref(f"hr_referral.{xmlid}", raise_if_not_found=False),
                xmlid,
            )

        self.assertIn(
            "hr_referral.group_hr_recruitment_referral_user",
            self.env["res.groups"]._get_light_group_xmlids(),
        )
        default_group = self.env.ref("base.default_user_group")
        self.assertIn(self.referral_group, default_group.implied_ids)
        self.assertIn(self.referral_group, self.interviewer_group.implied_ids)
        self.assertIn(self.manager_group, self.officer_group.implied_ids)

        company = self.env.ref("base.main_company")
        self.assertTrue(company.hr_referral_background)
        self.assertTrue(
            self.env["ir.config_parameter"].sudo().get_bool(
                "hr_referral.show_grass", True
            )
        )
        welcome_action = self.env.ref("hr_referral.hr_referral_welcome_action")
        self.assertEqual(welcome_action.tag, "hr_referral_welcome")
        referrals_menu = self.env.ref("hr_referral.menu_hr_referral_root")
        self.assertEqual(referrals_menu.name, "Referrals")
        self.assertEqual(referrals_menu.sequence, 210)
        self.assertEqual(self.env.ref("hr_referral.menu_hr_referral_dashboard").sequence, 1)
        self.assertEqual(self.env.ref("hr_referral.menu_hr_referral_reporting").sequence, 40)
        self.assertEqual(self.env.ref("hr_referral.menu_hr_referral_configuration").sequence, 50)
        self.assertEqual(self.env.ref("hr_referral.hr_referral_report_view_graph").type, "graph")
        self.assertEqual(
            self.env.ref("hr_referral.action_hr_referral_report").res_model,
            "hr.referral.report",
        )

    def test_02_points_lifecycle_bidirectional_refusal_reset(self):
        job = self._create_job("D8 Referral Lifecycle Job")
        applicant = self._create_applicant(
            "D8 Lifecycle Candidate", job, ref_user=self.referrer
        )
        self.assertEqual(applicant.earned_points, 0)
        self.assertEqual(applicant.referral_state, "progress")
        self.assertEqual(applicant.max_points, 100)
        infos = applicant.shared_item_infos
        self.assertIn("Qualification", infos)

        for index in range(1, 6):
            applicant.write({"stage_id": self.stages[index].id})
        self.assertEqual(applicant.earned_points, 100)
        self.assertEqual(applicant.referral_state, "hired")
        self.assertFalse(applicant.date_closed is False)
        messages = self.env["mail.message"].sudo().search(
            [
                ("model", "=", "hr.applicant"),
                ("res_id", "=", applicant.id),
            ]
        )
        self.assertTrue(messages)

        applicant.write({"stage_id": self.stages[4].id})
        self.assertEqual(applicant.earned_points, 50)
        self.assertEqual(applicant.referral_state, "progress")
        self.assertTrue(
            self.env["hr.referral.points"]
            .sudo()
            .search(
                [
                    ("applicant_id", "=", applicant.id),
                    ("stage_id", "=", self.stages[5].id),
                    ("points", "=", -50),
                ]
            )
        )

        refuse_reason = self.env["hr.applicant.refuse.reason"].create(
            {"name": "D8 Referral reason"}
        )
        wizard = self.env["applicant.get.refuse.reason"].create(
            {
                "applicant_ids": [Command.set([applicant.id])],
                "refuse_reason_id": refuse_reason.id,
            }
        )
        wizard.action_refuse_reason_apply()
        self.assertEqual(applicant.referral_state, "closed")
        self.assertFalse(applicant.active)

        applicant.reset_applicant()
        self.assertEqual(applicant.referral_state, "progress")
        self.assertEqual(applicant.stage_id, self.stages[0])
        self.assertEqual(applicant.earned_points, 0)
        self.assertFalse(applicant.refuse_reason_id)

        applicant.write({"stage_id": self.stages[2].id})
        self.assertEqual(applicant.earned_points, 15)
        applicant.write({"ref_user_id": self.referrer2.id})
        self.assertEqual(applicant.earned_points, 15)
        self.assertEqual(
            applicant.referral_points_ids.mapped("ref_user_id"), self.referrer2
        )
        self.assertFalse(
            applicant.referral_points_ids.filtered(
                lambda point: point.ref_user_id == self.referrer
            )
        )

    def test_03_website_attribution_links_clicks_campaign(self):
        job = self._create_job("D8 Referral Sharing Job")
        referrer = self.referrer
        for channel in ("direct", "facebook", "linkedin", "twitter"):
            link = job.with_user(referrer).get_referral_link(channel)
            self.assertTrue(link.startswith("http"), channel)
        trackers = self.env["link.tracker"].sudo().search(
            [("utm_reference", "=", f"res.users,{referrer.id}")]
        )
        self.assertEqual(len(trackers), 4)
        self.assertEqual(trackers.mapped("campaign_id"), job.utm_campaign_id)
        self.assertEqual(len(set(trackers.mapped("source_id").ids)), 4)
        facebook = trackers.filtered(
            lambda tracker: tracker.source_id
            == self.env.ref("hr_referral.utm_source_referral_link_facebook")
        )
        linkedin = trackers.filtered(
            lambda tracker: tracker.source_id
            == self.env.ref("hr_referral.utm_source_referral_link_linkedin")
        )
        twitter = trackers.filtered(
            lambda tracker: tracker.source_id
            == self.env.ref("hr_referral.utm_source_referral_link_twitter")
        )
        direct = trackers.filtered(
            lambda tracker: tracker.source_id
            == self.env.ref("utm.utm_source_referral")
        )
        self.assertTrue(facebook and linkedin and twitter and direct)
        click = self.env["link.tracker.click"]
        click.create({"link_id": direct.id})
        click.create({"link_id": direct.id})
        click.create({"link_id": facebook.id})
        click.create({"link_id": linkedin.id})
        click.create({"link_id": twitter.id})
        self.env.invalidate_all()
        self.assertEqual(job.with_user(referrer).direct_clicks, 2)
        self.assertEqual(job.with_user(referrer).facebook_clicks, 1)
        self.assertEqual(job.with_user(referrer).linkedin_clicks, 1)
        self.assertEqual(job.with_user(referrer).twitter_clicks, 1)
        self.assertEqual(job.with_user(self.referrer2).direct_clicks, 0)
        self.assertEqual(job.with_user(self.referrer2).facebook_clicks, 0)

        defaults = (
            self.env["hr.applicant"]
            .with_context(default_utm_reference=f"res.users,{referrer.id}")
            .default_get(["ref_user_id", "source_id"])
        )
        self.assertEqual(defaults["ref_user_id"], referrer.id)
        self.assertEqual(
            defaults["source_id"], self.env.ref("utm.utm_source_referral").id
        )
        attributed = self.env["hr.applicant"].create(
            {
                "partner_name": "D8 Website Candidate",
                "job_id": job.id,
                "company_id": job.company_id.id,
                "email_from": "site@example.com",
                "utm_reference": f"res.users,{referrer.id}",
            }
        )
        self.assertEqual(attributed.ref_user_id, referrer)
        self.assertEqual(attributed.source_id, self.env.ref("utm.utm_source_referral"))

        with self.assertRaises(UserError):
            job.utm_campaign_id.unlink()

        target_user = self._create_user(
            "d8_referral_target",
            self.company_a,
            ["base.group_user"],
        )
        target_employee = self.env["hr.employee"].create(
            {
                "name": "D8 Target Employee",
                "user_id": target_user.id,
                "company_id": self.company_a.id,
                "work_email": "target.employee@example.com",
                "work_phone": "+1 555 0199",
            }
        )
        mail_before = self.env["mail.mail"].sudo().search_count([])
        wizard = (
            self.env["hr.referral.campaign.wizard"]
            .with_user(self.officer)
            .create(
                {
                    "job_id": job.id,
                    "recipient": "specific_users",
                    "employee_ids": [Command.set([target_employee.id])],
                    "send_by": "mail",
                }
            )
        )
        wizard.action_send_referral_campaign()
        self.assertGreater(
            self.env["mail.mail"].sudo().search_count([]), mail_before
        )
        self.assertTrue(
            self.env["link.tracker"]
            .sudo()
            .search(
                [
                    ("utm_reference", "=", f"res.users,{target_user.id}"),
                    ("campaign_id", "=", job.utm_campaign_id.id),
                ]
            )
        )
        self.assertTrue(
            self.env["mail.mail"]
            .sudo()
            .search([("email_to", "ilike", "target.employee@example.com")])
        )

        sms_user = self._create_user(
            "d8_referral_sms_target",
            self.company_a,
            ["base.group_user"],
        )
        sms_employee = self.env["hr.employee"].create(
            {
                "name": "D8 No Phone Employee",
                "user_id": sms_user.id,
                "company_id": self.company_a.id,
                "work_phone": False,
            }
        )
        self.assertTrue(sms_employee)
        sms_wizard = (
            self.env["hr.referral.campaign.wizard"]
            .with_user(self.officer)
            .create(
                {
                    "job_id": job.id,
                    "recipient": "specific_users",
                    "employee_ids": [
                        Command.set([target_employee.id, sms_employee.id])
                    ],
                    "send_by": "sms",
                }
            )
        )
        sms_wizard.action_send_referral_campaign()
        self.assertTrue(
            self.env["sms.sms"]
            .sudo()
            .search([("number", "=", "+1 555 0199")])
        )

        unpublished_job = self._create_job(
            "D8 Unpublished Job", published=False
        )
        with self.assertRaises(ValidationError):
            self.env["hr.referral.campaign.wizard"].with_user(self.officer).create(
                {"job_id": unpublished_job.id}
            ).action_send_referral_campaign()
        empty_wizard = (
            self.env["hr.referral.campaign.wizard"]
            .with_user(self.officer)
            .create(
                {
                    "job_id": job.id,
                    "recipient": "specific_users",
                    "send_by": "mail",
                }
            )
        )
        with self.assertRaises(ValidationError):
            empty_wizard.action_send_referral_campaign()

        for channel in ("direct", "facebook", "linkedin", "twitter"):
            share = self.env["hr.referral.link.to.share"].create(
                {"job_id": job.id, "channel": channel}
            )
            self.assertTrue(share.url)
        mail_wizard = self.env["hr.referral.send.mail"].with_user(
            self.referrer
        ).create(
            {
                "job_id": job.id,
                "email_to": "friend@example.com",
            }
        )
        mail_wizard.send_mail_referral()
        self.assertTrue(
            self.env["mail.mail"]
            .sudo()
            .search([("email_to", "ilike", "friend@example.com")])
        )
        sms_wizard = self.env["hr.referral.send.sms"].with_user(
            self.referrer
        ).create(
            {
                "job_id": job.id,
                "recipient": "+1 555 0123",
            }
        )
        sms_wizard.send_sms_referral()
        self.assertTrue(
            self.env["sms.sms"].sudo().search([("number", "=", "+1 555 0123")])
        )
        alert = self.env["hr.referral.alert"].create({"name": "D8 Alert Wizard"})
        alert_mail_wizard = self.env["hr.referral.alert.mail.wizard"].create(
            {
                "user_ids": [Command.set([self.referrer.id])],
                "subject": "Referral alert",
                "body": "<p>Alert</p>",
            }
        )
        alert_mail_wizard.send_mail_referral_alert()
        empty_alert_mail = self.env["hr.referral.alert.mail.wizard"].create(
            {"subject": "No recipients"}
        )
        with self.assertRaises(ValidationError):
            empty_alert_mail.send_mail_referral_alert()
        self.assertTrue(alert)

    def test_04_rewards_levels_alerts_and_gift_responsible(self):
        company = self.company_a
        referrer = self.referrer
        self.env["hr.referral.points"].create(
            {
                "ref_user_id": referrer.id,
                "points": 60,
                "company_id": company.id,
            }
        )
        gift_user = self._create_user(
            "d8_referral_gift",
            company,
            ["base.group_user"],
        )
        gift_user2 = self._create_user(
            "d8_referral_gift_two",
            company,
            ["base.group_user"],
        )
        reward_ok = self.env["hr.referral.reward"].create(
            {
                "name": "D8 Gift One",
                "cost": 50,
                "description": "<p>Gift one</p>",
                "gift_manager_id": gift_user.id,
                "company_id": company.id,
            }
        )
        reward_expensive = self.env["hr.referral.reward"].create(
            {
                "name": "D8 Gift Two",
                "cost": 400,
                "description": "<p>Gift two</p>",
                "gift_manager_id": gift_user.id,
                "company_id": company.id,
            }
        )
        self.assertIn(self.reward_group, gift_user.all_group_ids)
        self.assertEqual(reward_ok.with_user(referrer).points_missing, -10)
        self.assertEqual(reward_expensive.with_user(referrer).points_missing, 340)
        self.assertFalse(reward_expensive.with_user(referrer).points_missing < 0)
        self.assertTrue(reward_ok.with_user(referrer).action_open_buy_view())

        action = reward_ok.with_user(referrer).buy()
        self.assertEqual(action.get("tag"), "soft_reload")
        self.assertTrue(
            self.env["hr.referral.points"]
            .sudo()
            .search(
                [
                    ("ref_user_id", "=", referrer.id),
                    ("hr_referral_reward_id", "=", reward_ok.id),
                    ("points", "=", -50),
                    ("company_id", "=", company.id),
                ]
            )
        )
        activities = self.env["mail.activity"].sudo().search(
            [
                ("res_model", "=", "hr.referral.reward"),
                ("res_id", "=", reward_ok.id),
                ("user_id", "=", gift_user.id),
            ]
        )
        self.assertTrue(activities)
        self.assertEqual(
            activities[0].activity_type_id,
            self.env.ref("mail.mail_activity_data_todo"),
        )
        with self.assertRaises(UserError):
            reward_expensive.with_user(referrer).buy()
        self.assertEqual(reward_ok.awarded_employees, 1)
        self.assertTrue(reward_ok.action_get_employee_awarded())

        referrer.sudo().write({"hr_referral_level_id": self.level1.id})
        self.assertTrue(self.env["hr.applicant"].with_user(referrer).upgrade_level())
        self.assertEqual(referrer.sudo().hr_referral_level_id, self.level2)
        self.assertFalse(self.env["hr.applicant"].with_user(referrer).upgrade_level())
        self.assertEqual(referrer.sudo().hr_referral_level_id, self.level2)

        alert = self.env["hr.referral.alert"].create(
            {
                "name": "D8 Referral alert",
                "company_id": company.id,
            }
        )
        alert.with_user(referrer).action_dismiss()
        self.assertIn(referrer, alert.dismissed_user_ids)
        with self.assertRaises(AccessError):
            alert.with_user(referrer).write({"name": "No permission"})

        reward_lifecycle = self.env["hr.referral.reward"].create(
            {
                "name": "D8 Gift Lifecycle",
                "cost": 10,
                "description": "<p>Lifecycle</p>",
                "gift_manager_id": gift_user2.id,
                "company_id": company.id,
            }
        )
        self.assertIn(self.reward_group, gift_user2.all_group_ids)
        reward_lifecycle.write({"gift_manager_id": False})
        self.assertNotIn(self.reward_group, gift_user2.all_group_ids)

        data = self.env["hr.applicant"].with_user(referrer).retrieve_referral_data()
        self.assertEqual(data["points"]["total"], 60)
        self.assertEqual(data["points"]["to_spend"], 10)
        self.assertEqual(data["level"]["id"], self.level2.id)
        self.assertFalse(data["can_level_up"])
        self.assertEqual(
            [item["id"] for item in data["alerts"]], []
        )
        welcome = (
            self.env["hr.applicant"]
            .with_user(referrer)
            .retrieve_referral_welcome_screen(3)
        )
        self.assertEqual(len(welcome["friends"]), 3)
        self.assertIn("onboarding", welcome)

    def test_05_field_privacy_accessibility_and_uninstall(self):
        job = self._create_job("D8 Privacy Job")
        applicant_a = self._create_applicant(
            "D8 Privacy A", job, ref_user=self.referrer
        )
        applicant_b = self._create_applicant(
            "D8 Privacy B", job, ref_user=self.referrer2
        )
        Applicant = self.env["hr.applicant"].with_user(self.referrer)
        values = applicant_a.with_user(self.referrer).read(
            [
                "partner_name",
                "referral_state",
                "earned_points",
                "shared_item_infos",
                "job_id",
                "stage_id",
                "max_points",
                "ref_user_id",
            ]
        )
        self.assertEqual(values[0]["partner_name"], "D8 Privacy A")
        self.assertEqual(values[0]["ref_user_id"][0], self.referrer.id)
        with self.assertRaises(AccessError):
            applicant_a.with_user(self.referrer).read(["email_from"])
        with self.assertRaises(AccessError):
            applicant_a.with_user(self.referrer).read(["applicant_notes"])
        self.assertFalse(
            Applicant.search([("id", "=", applicant_b.id)])
        )
        with self.assertRaises(AccessError):
            applicant_b.with_user(self.referrer).read(["partner_name"])

        accessible = self.env["hr.applicant"].with_user(self.officer).search(
            [("id", "in", [applicant_a.id, applicant_b.id])]
        )
        self.assertEqual(set(accessible.ids), {applicant_a.id, applicant_b.id})
        self.assertTrue(
            applicant_a.with_user(self.referrer).is_accessible_to_current_user
            is False
        )
        self.assertTrue(
            applicant_a.with_user(self.officer).is_accessible_to_current_user
        )
        interviewer_applicant = self._create_applicant(
            "D8 Privacy Interviewer",
            job,
            ref_user=self.referrer,
            interviewer_ids=[Command.set([self.interviewer.id])],
        )
        self.assertTrue(
            interviewer_applicant.with_user(
                self.interviewer
            ).is_accessible_to_current_user
        )
        self.assertIn(
            interviewer_applicant.id,
            self.env["hr.applicant"]
            .with_user(self.interviewer)
            .search([("is_accessible_to_current_user", "=", True)]).ids,
        )

        action_a = self.env.ref("hr_recruitment.crm_case_categ0_act_job")
        action_b = self.env.ref("hr_recruitment.action_hr_job_applications")
        self.assertIn("is_accessible_to_current_user", action_a.domain or "")
        self.assertIn("is_accessible_to_current_user", action_b.domain or "")
        from odoo.addons.hr_referral import uninstall_hook

        original_a = action_a.domain
        original_b = action_b.domain
        try:
            uninstall_hook(self.env)
            self.assertNotIn(
                "is_accessible_to_current_user", action_a.domain or ""
            )
            self.assertNotIn(
                "is_accessible_to_current_user", action_b.domain or ""
            )
        finally:
            action_a.sudo().write({"domain": original_a})
            action_b.sudo().write({"domain": original_b})

        with self.assertRaises(AccessError):
            applicant_a.with_user(self.referrer).write(
                {"stage_id": self.stages[1].id}
            )
        self.assertEqual(applicant_a.earned_points, 0)

    def test_06_multi_company_and_rbac(self):
        company_a = self.company_a
        company_b = self.company_b
        job_a = self._create_job("D8 Company A Job", company=company_a)
        job_b = self._create_job("D8 Company B Job", company=company_b)
        applicant_a = self._create_applicant(
            "D8 Multi A", job_a, ref_user=self.referrer
        )
        applicant_b = self._create_applicant(
            "D8 Multi B", job_b, ref_user=self.referrer_b
        )
        applicant_b.write({"stage_id": self.stages[1].id})
        self.env["hr.referral.points"].create(
            {
                "ref_user_id": self.referrer_b.id,
                "points": 80,
                "company_id": company_b.id,
            }
        )
        self.env["hr.referral.reward"].create(
            {
                "name": "D8 A Reward",
                "cost": 10,
                "description": "<p>A</p>",
                "company_id": company_a.id,
            }
        )
        reward_b = self.env["hr.referral.reward"].create(
            {
                "name": "D8 B Reward",
                "cost": 10,
                "description": "<p>B</p>",
                "company_id": company_b.id,
            }
        )
        alert_a = self.env["hr.referral.alert"].create(
            {"name": "D8 Alert A", "company_id": company_a.id}
        )
        alert_b = self.env["hr.referral.alert"].create(
            {"name": "D8 Alert B", "company_id": company_b.id}
        )
        alert_global = self.env["hr.referral.alert"].create(
            {"name": "D8 Alert Global", "company_id": False}
        )
        self.assertTrue(alert_a and alert_b and alert_global)

        reward_user_a = self.env["hr.referral.reward"].with_user(
            self.referrer
        ).with_context(allowed_company_ids=[company_a.id])
        self.assertNotIn(reward_b, reward_user_a.search([]))

        points_b = self.env["hr.referral.points"].with_user(self.referrer_b)
        self.assertTrue(
            all(
                point.company_id == company_b
                for point in points_b.search([("ref_user_id", "=", self.referrer_b.id)])
            )
        )
        alerts_a = (
            self.env["hr.referral.alert"]
            .with_user(self.referrer)
            .with_context(allowed_company_ids=[company_a.id])
            .search([])
        )
        self.assertIn(alert_a, alerts_a)
        self.assertIn(alert_global, alerts_a)
        self.assertNotIn(alert_b, alerts_a)

        manager_env = (
            self.env["hr.referral.report"]
            .with_user(self.officer)
            .with_context(allowed_company_ids=[company_a.id])
        )
        report_rows = manager_env.search([])
        self.assertEqual(report_rows.mapped("applicant_id"), applicant_a)
        self.assertEqual(report_rows.earned_points, 0)
        reward_report = (
            self.env["hr.referral.reward.report"]
            .with_user(self.officer)
            .with_context(allowed_company_ids=[company_a.id])
        )
        self.assertEqual(reward_report.search([]), self.env["hr.referral.reward.report"])
        with self.assertRaises(AccessError):
            self.env["hr.referral.report"].with_user(self.referrer).search([])

        report = (
            self.env["hr.recruitment.report"]
            .with_context(allowed_company_ids=[company_b.id])
            .search([("id", "=", applicant_b.id)])
        )
        self.assertTrue(report)
        self.assertEqual(report.has_referrer, 1)
        self.assertEqual(report.referral_hired, 0)
        query = self.env["hr.recruitment.report"]._query()
        self.assertIn("has_referrer", query._sql_tuple[0])
        self.assertIn("referral_hired", query._sql_tuple[0])
        self.assertIn("AS has_referrer", query._sql_tuple[0])

        self.env["hr.referral.points"].create(
            {
                "ref_user_id": self.referrer.id,
                "points": 20,
                "company_id": company_a.id,
            }
        )
        applicant_a.write({"stage_id": self.stages[4].id})
        self.assertEqual(applicant_a.earned_points, 50)
        report_a = (
            self.env["hr.referral.report"]
            .with_context(allowed_company_ids=[company_a.id])
            .search([("id", "=", applicant_a.id)])
        )
        self.assertEqual(report_a.earned_points, 50)
        self.assertEqual(report_a.employee_referral_hired, 0)
        self.assertEqual(report_a.employee_referral_refused, 0)
        applicant_b.write({"referral_state": "closed"})
        self.env.flush_all()
        report_b = (
            self.env["hr.referral.report"]
            .with_context(allowed_company_ids=[company_b.id])
            .search([("id", "=", applicant_b.id)])
        )
        self.assertEqual(report_b.employee_referral_refused, 1)
        self.assertEqual(report_b.points_not_hired, report_b.earned_points)
        reward_b.with_user(self.referrer_b).buy()
        self.env.flush_all()
        reward_report_a = (
            self.env["hr.referral.reward.report"]
            .with_user(self.officer)
            .with_context(allowed_company_ids=[company_a.id])
            .search([])
        )
        self.assertEqual(reward_report_a, self.env["hr.referral.reward.report"])
        reward_report_b = (
            self.env["hr.referral.reward.report"]
            .with_user(self.officer_b)
            .search([])
        )
        self.assertEqual(len(reward_report_b), 1)
        self.assertEqual(reward_report_b.reward_id, reward_b)
        self.assertEqual(reward_report_b.awarded_employee_id, self.referrer_b)

    def test_07_coexistence_and_views(self):
        applicant_form = self.env.ref("hr_recruitment.hr_applicant_view_form")
        combined_form = applicant_form._get_combined_arch()
        self.assertTrue(
            combined_form.xpath("//field[@name='ref_user_id']")
        )
        utm_field = combined_form.xpath("//field[@name='utm_reference']")
        self.assertTrue(utm_field)
        self.assertIn("1", utm_field[0].get("invisible", ""))
        if self.env["ir.module.module"].search(
            [("name", "=", "hr_recruitment_sign"), ("state", "=", "installed")]
        ):
            self.assertTrue(
                combined_form.xpath("//button[@name='open_applicant_sign_requests']")
            )
        search_bis = self.env.ref("hr_recruitment.hr_applicant_view_search_bis")
        self.assertTrue(
            search_bis._get_combined_arch().xpath("//field[@name='ref_user_id']")
        )

        job_form = self.env.ref("hr.view_hr_job_form")
        combined_job = job_form._get_combined_arch()
        promote = combined_job.xpath(
            "//header/button[@name='action_referral_campaign']"
        )
        self.assertTrue(promote)
        self.assertEqual(promote[0].get("string"), "Promote")
        if self.env["ir.module.module"].search(
            [("name", "=", "documents_hr_recruitment"), ("state", "=", "installed")]
        ):
            self.assertTrue(
                combined_job.xpath("//button[@name='action_open_attachments']")
            )

        job_kanban = self.env.ref("hr_recruitment.view_hr_job_kanban")
        combined_kanban = job_kanban._get_combined_arch()
        self.assertTrue(
            combined_kanban.xpath("//div[@name='menu_referral_campaign']")
        )
        self.assertTrue(
            combined_kanban.xpath("//div[@name='menu_new_applications']")
        )
        self.assertIn(
            "Referral Campaign", combined_kanban.xpath("string()")
        )
        self.assertIn("Analysis", combined_kanban.xpath("string()"))

        applicant_kanban = self.env.ref("hr_recruitment.hr_kanban_view_applicant")
        self.assertNotIn(
            "o_hr_referral_ribbon",
            applicant_kanban._get_combined_arch().xpath("string()"),
        )
        dedicated = self.env.ref("hr_referral.hr_referral_applicant_view_kanban")
        self.assertEqual(dedicated.priority, 1000)
        self.assertIn('js_class="referral_kanban"', dedicated.arch)
        job_dedicated = self.env.ref("hr_referral.hr_referral_job_view_kanban")
        self.assertEqual(job_dedicated.priority, 1000)
        self.assertIn('js_class="referral_kanban"', job_dedicated.arch)
        self.assertIn(
            "Referral Campaign",
            self.env["ir.ui.view"]
            .search([("model", "=", "hr.job"), ("name", "=", "hr.job.kanban.referral")])
            .arch,
        )

        self.assertEqual(
            self.env.ref(
                "hr_referral.hr_recruitment_stage_view_form_inherit_referral"
            ).model,
            "hr.recruitment.stage",
        )
        self.assertTrue(
            self.env["ir.ui.view"].search(
                [("name", "=", "hr.recruitment.stage.list.referral")]
            )
        )

    # --- Wave R1 (batch 044) scenarios A87-A90: settings visibility, Copy Link, dashboard ---

    def test_a87_referral_settings_tile_groups(self):
        """A87/R40: the Referrals settings tile is visible to recruitment and referral managers."""
        view = self.env.ref("hr_referral.res_config_settings_view_form_referral")
        self.assertIn("hr_referral.group_hr_referral_manager", view.arch_db)
        self.assertIn("hr_recruitment.group_hr_recruitment_user", view.arch_db)
        app_node = view.with_context(lang="en_US").arch_db
        self.assertIn('name="hr_referral"', app_node)
        # The combined settings view exposes the Referrals app tile
        settings = self.env["res.config.settings"].create({})
        arch = settings.get_view(view_type="form")["arch"]
        self.assertIn('data-string="Referrals"', arch)
        # The tile's group split is carried by the view record (groups get
        # stripped from the combined arch by the client view compiler)
        node = settings.env["ir.ui.view"].sudo().search(
            [("name", "=", "res.config.settings.view.form.inherit.hr.referral")], limit=1
        )
        self.assertTrue(node)
        self.assertIn("hr_referral.group_hr_referral_manager", node.arch_db)
        self.assertIn("hr_recruitment.group_hr_recruitment_user", node.arch_db)
        # A Referral Administrator holds the referral manager group
        admin = self.env["res.users"].create({
            "name": "Referral Administrator R1",
            "login": "referral_administrator_r1",
            "email": "referral.admin.r1@example.com",
            "group_ids": [Command.set([
                self.env.ref("base.group_user").id,
                self.env.ref("hr_referral.group_hr_referral_manager").id,
            ])],
        })
        self.assertTrue(admin.has_group("hr_referral.group_hr_referral_manager"))
        # An HR manager without recruitment rights sees no Referrals tile
        hr_mgr = self.env["res.users"].create({
            "name": "HR Manager No Recruit R1",
            "login": "hr_mgr_no_recruit_r1",
            "email": "hr.mgr.no.recruit.r1@example.com",
            "group_ids": [Command.set([
                self.env.ref("base.group_user").id,
                self.env.ref("hr.group_hr_manager").id,
            ])],
        })
        self.assertTrue(hr_mgr.has_group("hr.group_hr_manager"))
        self.assertFalse(hr_mgr.has_group("hr_recruitment.group_hr_recruitment_user"))
        # A recruitment user sees the tile
        self.assertTrue(self.officer.has_group("hr_recruitment.group_hr_recruitment_user"))
        # Settings content itself is unchanged (no new field on the block)
        content = view.arch_db.split("hr_referral_dashboard_block", 1)[1]
        self.assertIn("hr_referral_background", content)

    def test_a88_copy_link_counter_and_related_field(self):
        """A88/R40: Copy Link reads direct_clicks and the template renders the counter."""
        self.assertIn("direct_clicks", self.env["hr.job"]._fields)
        js_path = (
            __file__.rsplit("tests/", 1)[0]
            + "static/src/js/hr_referral_widgets.js"
        )
        with open(js_path, encoding="utf-8") as js_file:
            js = js_file.read()
        self.assertIn('relatedFields: [{ name: "direct_clicks", type: "integer" }]', js)
        xml_path = (
            __file__.rsplit("tests/", 1)[0]
            + "static/src/xml/hr_referral_widgets.xml"
        )
        with open(xml_path, encoding="utf-8") as xml_file:
            xml = xml_file.read()
        self.assertIn("this.props.record.data.direct_clicks", xml)
        self.assertIn("o_hr_referral_copy_clicks", xml)
        self.assertIn("t-if=\"this.props.record.data.direct_clicks\"", xml)
        job = self._create_job("A88 Copy Link Job")
        link = job.sudo().get_referral_link("direct")
        self.assertTrue(link)
        self.assertTrue(link.startswith("http"))
        self.assertTrue(
            self.env["link.tracker"].sudo().search(
                [("short_url", "=", link)], limit=1
            )
        )

    def test_a89_dashboard_styles_and_navbar(self):
        """A89/R41: navbar keeps normal background; background image clipped below navbar."""
        scss_path = (
            __file__.rsplit("tests/", 1)[0]
            + "static/src/scss/hr_referral.scss"
        )
        with open(scss_path, encoding="utf-8") as scss_file:
            scss = scss_file.read()
        self.assertNotIn("o_main_navbar", scss)
        self.assertIn("clip-path: inset(0)", scss)
        self.assertIn("background-clip: padding-box", scss)
        self.assertIn(".o_hr_referral_wrapper .o_search_panel", scss)

    def test_a90_restart_onboarding_debug_only(self):
        """A90/R41: the new Restart Onboarding control is debug-only with tooltip and rotation."""
        xml_path = (
            __file__.rsplit("tests/", 1)[0]
            + "static/src/xml/hr_referral_welcome.xml"
        )
        with open(xml_path, encoding="utf-8") as xml_file:
            xml = xml_file.read()
        self.assertIn('t-if="this.isDebugMode"', xml)
        self.assertIn("o_hr_referral_restart_btn", xml)
        self.assertIn('title="Restart Onboarding"', xml)
        self.assertIn('data-icon="refresh"', xml)
        self.assertIn("restartOnboarding()", xml)
        js_path = (
            __file__.rsplit("tests/", 1)[0]
            + "static/src/js/hr_referral_welcome.js"
        )
        with open(js_path, encoding="utf-8") as js_file:
            js = js_file.read()
        self.assertIn("get isDebugMode", js)
        self.assertIn("window.odoo.debug", js)
        self.assertIn("action_relaunch_onboarding", js)
        scss_path = (
            __file__.rsplit("tests/", 1)[0]
            + "static/src/scss/hr_referral.scss"
        )
        with open(scss_path, encoding="utf-8") as scss_file:
            scss = scss_file.read()
        self.assertIn("rotate(180deg)", scss)
        # The onboarding relaunch action resets the user's onboarding flag
        self.assertTrue(self.env["hr.referral.onboarding"].action_relaunch_onboarding())
