# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestFieldServiceDeltaBackend(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "FS Delta Branch B"})
        cls.customer = cls.env["res.partner"].create(
            {
                "name": "FS Delta Customer",
                "email": "delta_customer@example.com",
                "street": "5 Delta St",
                "city": "Brussels",
                "zip": "1000",
                "partner_latitude": 50.8503,
                "partner_longitude": 4.3517,
                "company_id": cls.company_a.id,
            }
        )
        cls.manager_user = cls.env["res.users"].create(
            {
                "name": "FS Delta Manager",
                "login": "fs_delta_manager",
                "email": "fs_delta_manager@example.com",
                "company_id": cls.company_a.id,
                "company_ids": [(6, 0, [cls.company_a.id, cls.company_b.id])],
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("planning.group_planning_manager").id,
                        ],
                    )
                ],
            }
        )
        cls.technician_user = cls.env["res.users"].create(
            {
                "name": "FS Delta Technician",
                "login": "fs_delta_technician",
                "email": "fs_delta_technician@example.com",
                "company_id": cls.company_a.id,
                "company_ids": [(6, 0, [cls.company_a.id])],
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("planning.group_planning_user").id,
                        ],
                    )
                ],
            }
        )
        cls.other_user = cls.env["res.users"].create(
            {
                "name": "FS Delta Other",
                "login": "fs_delta_other",
                "company_id": cls.company_a.id,
                "company_ids": [(6, 0, [cls.company_a.id])],
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("planning.group_planning_user").id,
                        ],
                    )
                ],
            }
        )
        cls.employee = cls.env["hr.employee"].create(
            {
                "name": "FS Delta Employee",
                "user_id": cls.technician_user.id,
                "company_id": cls.company_a.id,
                "work_email": "fs_delta_employee@example.com",
            }
        )
        cls.resource = cls.employee.resource_id
        cls.other_employee = cls.env["hr.employee"].create(
            {
                "name": "FS Delta Other Employee",
                "user_id": cls.other_user.id,
                "company_id": cls.company_a.id,
                "work_email": "fs_delta_other_emp@example.com",
            }
        )
        cls.other_resource = cls.other_employee.resource_id
        cls.work_partner = cls.env["res.partner"].create(
            {
                "name": "FS Delta Work Location",
                "partner_latitude": 50.84,
                "partner_longitude": 4.34,
                "company_id": cls.company_a.id,
            }
        )
        cls.employee.work_contact_id = cls.work_partner
        cls.group_report = cls.env.ref("planning.group_field_service_allow_customer_report")
        cls.group_rating = cls.env.ref("planning.group_field_service_allow_customer_ratings")
        cls.group_geo = cls.env.ref("planning.group_field_service_allow_geolocation")
        cls.work_calendar = cls.env["resource.calendar"].create(
            {
                "name": "FS Delta 8h Days",
                "company_id": cls.company_a.id,
                "attendance_ids": [
                    (
                        0,
                        0,
                        {
                            "dayofweek": str(day),
                            "hour_from": 8.0,
                            "hour_to": 16.0,
                            "day_period": "morning",
                        },
                    )
                    for day in range(7)
                ],
            }
        )
        cls.cal_employee = cls.env["hr.employee"].create(
            {
                "name": "FS Delta Calendar Employee",
                "company_id": cls.company_a.id,
                "resource_calendar_id": cls.work_calendar.id,
            }
        )
        cls.cal_resource = cls.cal_employee.resource_id

    def _make_slot(self, **vals):
        start = vals.pop(
            "start_datetime",
            fields.Datetime.now().replace(microsecond=0) + timedelta(days=2, hours=1),
        )
        end = vals.pop("end_datetime", start + timedelta(hours=2))
        vals.setdefault("partner_id", self.customer.id)
        vals.setdefault("resource_ids", [(6, 0, [self.resource.id])])
        vals.setdefault("company_id", self.company_a.id)
        return (
            self.env["planning.slot"]
            .with_user(self.manager_user)
            .create(
                {
                    "start_datetime": start,
                    "end_datetime": end,
                    **vals,
                }
            )
        )

    def test_a14_in_schedule_break_and_allocation(self):
        # material-only interventions: 8h span, 6h allocated -> 2h break; in-schedule
        # break = 2h because the material's 8h working span sits inside the 10h shift
        material = self.env["resource.resource"].create(
            {
                "name": "FS Delta Van Kit",
                "resource_type": "material",
                "company_id": self.company_a.id,
                "calendar_id": self.work_calendar.id,
            }
        )
        day_a = fields.Datetime.now().replace(
            hour=0, minute=0, second=0, microsecond=0
        ) + timedelta(days=2)
        slot_a = self._make_slot(
            start_datetime=day_a + timedelta(hours=8),
            end_datetime=day_a + timedelta(hours=16),
            resource_ids=[(6, 0, [material.id])],
            allocated_hours=6.0,
        )
        slot_b = self._make_slot(
            start_datetime=day_a + timedelta(hours=8),
            end_datetime=day_a + timedelta(hours=16),
            resource_ids=[(6, 0, [material.id])],
            allocated_hours=6.0,
        )
        self.assertAlmostEqual(slot_a.break_time, 2.0, places=2)
        self.assertAlmostEqual(slot_b.break_time, 2.0, places=2)
        self.assertAlmostEqual(slot_a._get_in_schedule_break_time(), 2.0, places=2)
        (slot_a | slot_b).write({"allocated_hours": 6.0})
        self.assertAlmostEqual(slot_a.break_time, 2.0, places=2)
        self.assertAlmostEqual(slot_b.break_time, 2.0, places=2)
        self.assertAlmostEqual(slot_a.allocated_percentage, 75.0, places=2)
        self.assertAlmostEqual(slot_b.allocated_percentage, 75.0, places=2)
        # shift spanning non-working time: span 12h (06:00-18:00), working 8h (08:00-16:00)
        # break = 12 - 6 = 6h; in-schedule = 6 - (12 - 8) = 2h; 6 / (6 + 2) = 75%
        day = fields.Datetime.now().replace(
            hour=0, minute=0, second=0, microsecond=0
        ) + timedelta(days=2)
        span_start = day + timedelta(hours=6)
        non_work_slot = self._make_slot(
            start_datetime=span_start,
            end_datetime=span_start + timedelta(hours=12),
            resource_ids=[(6, 0, [self.cal_resource.id])],
            allocated_hours=6.0,
        )
        self.assertAlmostEqual(non_work_slot._get_in_schedule_break_time(), 2.0, places=2)
        self.assertAlmostEqual(non_work_slot.allocated_percentage, 75.0, places=2)

    def test_a14b_onchange_break_time(self):
        day = fields.Datetime.now().replace(
            hour=0, minute=0, second=0, microsecond=0
        ) + timedelta(days=3)
        slot = self._make_slot(
            start_datetime=day + timedelta(hours=8),
            end_datetime=day + timedelta(hours=20),
            resource_ids=[(6, 0, [self.cal_resource.id])],
            allocated_hours=6.0,
        )
        self.assertAlmostEqual(slot.allocated_percentage, 75.0, places=2)
        form = Form(slot)
        form.break_time = 4.0
        self.assertAlmostEqual(form.allocated_hours, 8.0, places=2)
        self.assertAlmostEqual(form.allocated_percentage, 100.0, places=2)

    def test_a15_editable_for_assigned_non_manager(self):
        slot = self._make_slot(state="2_published")
        self.assertTrue(slot.with_user(self.manager_user).can_edit)
        self.assertTrue(slot.with_user(self.technician_user).can_edit)
        self.assertFalse(slot.with_user(self.other_user).can_edit)
        draft_slot = self._make_slot(state="1_draft")
        self.assertTrue(draft_slot.with_user(self.manager_user).can_edit)

    def test_a16_self_unassign_guard(self):
        self.company_a.write(
            {
                "planning_employee_unavailabilities": "switch",
                "planning_self_unassign_days_before": 0,
            }
        )
        slot = self._make_slot(state="2_published")
        with self.assertRaises(UserError) as ctx:
            slot.with_user(self.technician_user).write(
                {"resource_ids": [(6, 0, [self.other_resource.id])]}
            )
        self.assertIn("company policy", str(ctx.exception))
        slot.with_user(self.technician_user).write(
            {"resource_ids": [(4, self.other_resource.id)]}
        )
        self.assertIn(self.other_resource, slot.resource_ids)
        slot.with_user(self.manager_user).write(
            {"resource_ids": [(6, 0, [self.other_resource.id])]}
        )
        self.company_a.write({"planning_employee_unavailabilities": "unassign"})
        slot2 = self._make_slot(state="2_published")
        slot2.with_user(self.technician_user).write({"resource_ids": [(6, 0, [])]})
        self.assertFalse(slot2.resource_ids)

    def test_a15b_self_unassign_onchange_warning(self):
        self.company_a.write({"planning_employee_unavailabilities": "switch"})
        slot = self._make_slot(state="2_published")
        new_slot = (
            self.env["planning.slot"]
            .with_user(self.technician_user)
            .new(
                {
                    "state": "2_published",
                    "resource_ids": [(6, 0, [self.other_resource.id])],
                    "partner_id": self.customer.id,
                    "start_datetime": slot.start_datetime,
                    "end_datetime": slot.end_datetime,
                },
                origin=slot,
            )
        )
        warning = new_slot._onchange_resource_ids()
        self.assertTrue(warning)
        self.assertIn("company policy", warning["warning"]["message"])
        self.company_a.write({"planning_employee_unavailabilities": "unassign"})
        slot.invalidate_recordset()
        self.assertFalse(
            self.env["planning.slot"]
            .with_user(self.technician_user)
            .new(
                {
                    "state": "2_published",
                    "resource_ids": [(6, 0, [self.other_resource.id])],
                    "partner_id": self.customer.id,
                    "start_datetime": slot.start_datetime,
                    "end_datetime": slot.end_datetime,
                },
                origin=slot,
            )
            ._onchange_resource_ids()
        )

    def test_a16b_work_location_without_hr_rights(self):
        partner = self.resource.with_user(self.manager_user)._get_work_location(
            company=self.company_a
        )
        self.assertEqual(partner, self.work_partner)
        self.assertTrue(partner.partner_latitude or partner.partner_longitude)
        # fallback to the company partner when the employee has no address
        company = self.env["res.company"].create({"name": "FS Delta No Address Co"})
        calendar = self.env["resource.resource"].create(
            {
                "name": "FS Delta Bare Resource",
                "resource_type": "user",
                "company_id": company.id,
            }
        )
        fallback = calendar.with_user(self.manager_user)._get_work_location(company=company)
        self.assertEqual(fallback, company.partner_id)

    def test_a17_report_access_check(self):
        slot = self._make_slot(state="4_completed")
        self.group_report.write({"implied_ids": [(4, self.env.ref("base.group_user").id)]})
        values = self.env[
            "report.planning_field_service.worksheet_custom"
        ]._get_report_values(slot.ids)
        self.assertEqual(values["doc_ids"], slot.ids)
        portal_user = self.env["res.users"].create(
            {
                "name": "FS Delta Portal",
                "login": "fs_delta_portal",
                "partner_id": self.customer.id,
                "group_ids": [(6, 0, [self.env.ref("base.group_portal").id])],
            }
        )
        with self.assertRaises(AccessError):
            self.env["report.planning_field_service.worksheet_custom"].with_user(
                portal_user
            )._get_report_values(slot.ids)
        report_action = self.env["ir.actions.report"].with_user(portal_user)
        with self.assertRaises(AccessError):
            report_action._render_qweb_html(
                "planning_field_service.intervention_report", slot.ids
            )
        html, _rtype = self.env["ir.actions.report"]._render_qweb_html(
            "planning_field_service.intervention_report", slot.ids
        )
        self.assertIn(b"Field Service Report", html)

    def test_a19_confirmation_once_and_company_template(self):
        company = self.company_a
        template = self.env.ref(
            "planning_field_service.mail_template_data_intervention_details"
        )
        company.write(
            {
                "field_service_confirmation_email": True,
                "field_service_confirmation_mail_template_id": template.id,
            }
        )
        slot = self._make_slot(state="1_draft")
        self.assertTrue(slot.action_send())
        slot.invalidate_recordset()
        self.assertEqual(slot.state, "2_published")
        mails = self.env["mail.mail"].sudo().search(
            [
                ("subject", "ilike", "Intervention scheduled"),
                ("mail_message_id.model", "=", "planning.slot"),
                ("mail_message_id.res_id", "=", slot.id),
            ]
        )
        self.assertEqual(len(mails), 1)
        self.assertIn(self.customer, mails[0].recipient_ids)
        slot.action_send()
        self.assertEqual(
            self.env["mail.mail"].sudo().search_count(
                [
                    ("subject", "ilike", "Intervention scheduled"),
                    ("mail_message_id.res_id", "=", slot.id),
                ]
            ),
            1,
        )
        company.write({"field_service_confirmation_email": False})
        slot2 = self._make_slot(state="1_draft")
        slot2.action_send()
        self.assertEqual(
            self.env["mail.mail"].sudo().search_count(
                [
                    ("subject", "ilike", "Intervention scheduled"),
                    ("mail_message_id.res_id", "=", slot2.id),
                ]
            ),
            0,
        )
        # no template configured -> no fallback template, nothing sent
        company.write(
            {
                "field_service_confirmation_email": True,
                "field_service_confirmation_mail_template_id": False,
            }
        )
        slot3 = self._make_slot(state="1_draft")
        slot3.action_send()
        self.assertEqual(
            self.env["mail.mail"].sudo().search_count(
                [
                    ("subject", "ilike", "Intervention scheduled"),
                    ("mail_message_id.res_id", "=", slot3.id),
                ]
            ),
            0,
        )

    def test_a19c_confirmation_without_employee_work_email(self):
        company = self.company_a
        template = self.env.ref(
            "planning_field_service.mail_template_data_intervention_details"
        )
        company.write(
            {
                "field_service_confirmation_email": True,
                "field_service_confirmation_mail_template_id": template.id,
            }
        )
        silent_employee = self.env["hr.employee"].create(
            {
                "name": "FS Delta Silent Employee",
                "company_id": company.id,
            }
        )
        slot = self._make_slot(
            state="1_draft",
            resource_ids=[(6, 0, [silent_employee.resource_id.id])],
        )
        slot.action_send()
        slot.invalidate_recordset()
        self.assertEqual(slot.state, "2_published")
        self.assertEqual(
            self.env["mail.mail"].sudo().search_count(
                [
                    ("subject", "ilike", "Intervention scheduled"),
                    ("mail_message_id.res_id", "=", slot.id),
                ]
            ),
            1,
        )
        # The schedule notice to the employee is skipped (no work email), but that
        # must not suppress the customer confirmation.
        self.assertEqual(
            self.env["mail.mail"].sudo().search_count(
                [
                    ("subject", "ilike", "New shift scheduled"),
                    ("mail_message_id.res_id", "=", slot.id),
                ]
            ),
            0,
        )

    def test_a19b_batch_and_wizard_only_publish_draft(self):
        company = self.company_a
        template = self.env.ref(
            "planning_field_service.mail_template_data_intervention_details"
        )
        company.write(
            {
                "field_service_confirmation_email": True,
                "field_service_confirmation_mail_template_id": template.id,
            }
        )
        draft_slot = self._make_slot(state="1_draft")
        published_slot = self._make_slot(state="2_published")
        (draft_slot | published_slot).action_planning_publish_and_send()
        self.assertEqual(
            self.env["mail.mail"].sudo().search_count(
                [
                    ("subject", "ilike", "Intervention scheduled"),
                    ("mail_message_id.res_id", "=", draft_slot.id),
                ]
            ),
            1,
        )
        self.assertEqual(
            self.env["mail.mail"].sudo().search_count(
                [
                    ("subject", "ilike", "Intervention scheduled"),
                    ("mail_message_id.res_id", "=", published_slot.id),
                ]
            ),
            0,
        )

    def test_a20_rating_partner_and_single_request(self):
        self.env.ref("base.group_user").write({"implied_ids": [(4, self.group_rating.id)]})
        # The sale-timesheet bridge enables customer reports for internal users;
        # remove that implication so the completed intervention has no report
        # available for signature (A20 first case).
        if self.group_report in self.env.ref("base.group_user").implied_ids:
            self.env.ref("base.group_user").write(
                {"implied_ids": [(3, self.group_report.id)]}
            )
        template = self.env.ref("planning_field_service.mail_template_rating_request")
        self.env["ir.config_parameter"].sudo().set_str(
            "planning_field_service.rating_shift_request_mail_template_id", str(template.id)
        )
        slot = self._make_slot(state="3_in_progress")
        self.assertEqual(slot._rating_get_operator(), self.work_partner)
        self.assertEqual(slot._rating_get_partner(), self.customer)
        slot.action_complete()
        ratings = self.env["rating.rating"].sudo().search(
            [("res_model", "=", "planning.slot"), ("res_id", "=", slot.id)]
        )
        self.assertEqual(len(ratings), 1)
        self.assertEqual(ratings.rated_partner_id, self.work_partner)
        self.assertEqual(ratings.partner_id, self.customer)
        # status-bar completion returns the report send and creates no rating
        slot_sb = self._make_slot(state="3_in_progress")
        result = slot_sb.action_complete(from_status_bar=True)
        self.assertIsInstance(result, dict)
        self.assertEqual(result.get("res_model"), "mail.compose.message")
        self.assertFalse(
            self.env["rating.rating"].sudo().search(
                [("res_model", "=", "planning.slot"), ("res_id", "=", slot_sb.id)]
            )
        )

    def test_a20b_rating_without_template_sends_nothing(self):
        self.env.ref("base.group_user").write({"implied_ids": [(4, self.group_rating.id)]})
        self.env["ir.config_parameter"].sudo().set_str(
            "planning_field_service.rating_shift_request_mail_template_id", "0"
        )
        slot = self._make_slot(state="3_in_progress")
        slot._send_intervention_rating_mail()
        self.assertFalse(
            self.env["rating.rating"].sudo().search(
                [("res_model", "=", "planning.slot"), ("res_id", "=", slot.id)]
            )
        )

    def test_a21_sign_in_public_division(self):
        start = fields.Datetime.now().replace(microsecond=0) - timedelta(hours=3)
        slot = self._make_slot(
            start_datetime=start,
            end_datetime=start + timedelta(hours=1),
            state="2_published",
            resource_ids=[(6, 0, [self.resource.id, self.other_resource.id])],
        )
        slot.allocated_hours = 2.0
        slot.with_user(self.technician_user).action_sign_in()
        slot.invalidate_recordset()
        expected = fields.Datetime.now() + timedelta(hours=1.0)
        self.assertAlmostEqual(
            (slot.end_datetime - expected).total_seconds(), 0.0, delta=120
        )

    def test_a22_template_hooks_toggle_off_and_rating_delete_error(self):
        company = self.company_a
        template = self.env.ref(
            "planning_field_service.mail_template_data_intervention_details"
        )
        company.write(
            {
                "field_service_confirmation_email": True,
                "field_service_confirmation_mail_template_id": template.id,
            }
        )
        template.action_archive()
        self.assertFalse(company.field_service_confirmation_email)
        self.assertFalse(company.field_service_confirmation_mail_template_id)
        rating_template = self.env.ref("planning_field_service.mail_template_rating_request")
        self.env["ir.config_parameter"].sudo().set_str(
            "planning_field_service.rating_shift_request_mail_template_id",
            str(rating_template.id),
        )
        with self.assertRaises(UserError):
            rating_template.unlink()
        rating_template.action_archive()
        self.assertFalse(rating_template.active)

    def test_a16c_geolocation_note_map_link(self):
        self.env.ref("base.group_user").write({"implied_ids": [(4, self.group_geo.id)]})
        slot = self._make_slot(state="2_published")
        lan_partner = self.work_partner
        lan_partner.write({"partner_latitude": 50.84, "partner_longitude": 0.0})
        self.work_partner.invalidate_recordset()
        before_ids = set(slot.sudo().message_ids.ids)
        slot.with_user(self.technician_user)._send_geolocation(message="start")
        notes = slot.sudo().message_ids.filtered(lambda m: m.id not in before_ids)
        body_2 = " ".join(str(m.body or "") for m in notes)
        self.assertIn("Location capture", body_2)
        self.assertNotIn("openstreetmap.org", body_2)
        lan_partner.write({"partner_latitude": 50.84, "partner_longitude": 4.34})
        self.work_partner.invalidate_recordset()
        before_ids = set(slot.sudo().message_ids.ids)
        slot.with_user(self.technician_user)._send_geolocation(message="complete")
        notes = slot.sudo().message_ids.filtered(lambda m: m.id not in before_ids)
        body_1 = " ".join(str(m.body or "") for m in notes)
        self.assertIn("openstreetmap.org", body_1)
        self.assertIn("map=16", body_1)
        # action_open_map_navigation unchanged
        action = slot.action_open_map_navigation()
        self.assertEqual(action.get("type"), "ir.actions.act_url")
        self.assertIn("openstreetmap.org/search", action.get("url", ""))


@tagged("post_install", "-at_install")
class TestFieldServiceDeltaPortal(HttpCase):
    def test_a18_portal_sign_modal_wrapping(self):
        customer = self.env["res.partner"].create(
            {"name": "FS Delta Portal Customer", "email": "portal_delta@example.com"}
        )
        report_group = self.env.ref("planning.group_field_service_allow_customer_report")
        self.env.ref("base.group_user").write({"implied_ids": [(4, report_group.id)]})
        self.env["res.users"].create(
            {
                "name": "FS Delta Portal User",
                "login": "fs_delta_portal_user",
                "password": "fs_delta_portal_user",
                "partner_id": customer.id,
                "group_ids": [(6, 0, [self.env.ref("base.group_portal").id])],
            }
        )
        slot = (
            self.env["planning.slot"]
            .sudo()
            .create(
                {
                    "start_datetime": fields.Datetime.now() - timedelta(hours=2),
                    "end_datetime": fields.Datetime.now() - timedelta(hours=1),
                    "partner_id": customer.id,
                    "state": "4_completed",
                }
            )
        )
        self.authenticate("fs_delta_portal_user", "fs_delta_portal_user")
        token = slot._portal_ensure_token()
        res = self.url_open(f"/my/field-service/{slot.id}?access_token={token}")
        self.assertEqual(res.status_code, 200)
        content = res.content.decode()
        self.assertIn("o_fsm_sign_report_modal", content)
        self.assertIn("modal-fullscreen-sm-down", content)
        self.assertIn("o_fsm_portal_sign_close_landscape", content)
        self.assertIn("field_service_sign_form", content)
        self.assertIn("o_fsm_portal_sign_action", content)
        # R20/A18: the rendered form must carry concrete sign URL/token values,
        # never literal QWeb placeholders in the inline script.
        self.assertNotIn("{{ intervention.id }}", content)
        self.assertNotIn("{{ access_token }}", content)
        self.assertNotIn("%7B%7B", content)
        self.assertIn(
            f'data-sign-url="/my/field-service/{slot.id}/sign"', content
        )
        self.assertIn(f'data-access-token="{token}"', content)
        frontend_paths = self.env["ir.asset"].sudo()._get_asset_paths(
            "web.assets_frontend", {}
        )
        backend_paths = self.env["ir.asset"].sudo()._get_asset_paths(
            "web.assets_backend", {}
        )
        self.assertTrue(
            any("field_service_portal.css" in str(p) for p in frontend_paths)
        )
        self.assertFalse(
            any("field_service_portal.css" in str(p) for p in backend_paths)
        )

        # Execute the modal submit in a live browser and capture the fetch call:
        # it must target the concrete /sign URL with the rendered access token.
        script = """
(async () => {
    const waitFor = async (sel, ms = 15000) => {
        const end = Date.now() + ms;
        while (Date.now() < end) {
            const el = document.querySelector(sel);
            if (el) return el;
            await new Promise((r) => setTimeout(r, 100));
        }
        throw new Error("Timed out waiting for " + sel);
    };
    const btn = await waitFor(".o_fsm_portal_sign_action");
    btn.click();
    await waitFor("#o_fsm_sign_report_modal.show");
    const form = document.getElementById("field_service_sign_form");
    form.querySelector("input[name=signer_name]").value = "Live Signer";
    let captured = null;
    const originalFetch = window.fetch;
    window.fetch = function (url, options) {
        captured = {
            url: String(url),
            body: options && options.body ? String(options.body) : "",
        };
        return Promise.resolve(
            new Response(JSON.stringify({ result: { error: "stubbed" } }), {
                status: 200,
                headers: { "Content-Type": "application/json" },
            })
        );
    };
    try {
        form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
        for (let i = 0; i < 50 && !captured; i++) {
            await new Promise((r) => setTimeout(r, 100));
        }
    } finally {
        window.fetch = originalFetch;
    }
    if (!captured) throw new Error("Sign form did not call fetch");
    if (!captured.url.startsWith("/my/field-service/") || !captured.url.endsWith("/sign"))
        throw new Error("Bad sign URL: " + captured.url);
    if (captured.url.includes("{{") || captured.url.includes("%7B%7B"))
        throw new Error("Literal QWeb placeholder in sign URL: " + captured.url);
    const payload = JSON.parse(captured.body);
    if (!payload.params || payload.params.access_token !== form.dataset.accessToken)
        throw new Error("Access token mismatch in sign payload");
    if (payload.params.name !== "Live Signer")
        throw new Error("Signer name missing in sign payload");
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        self.browser_js(
            f"/my/field-service/{slot.id}?access_token={token}",
            script,
            "",
            login="fs_delta_portal_user",
            timeout=120,
        )
