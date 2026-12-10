# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestEventEnterpriseViews(TransactionCase):
    def test_event_window_actions_include_enterprise_modes(self):
        events_act = self.env.ref("event.action_event_view")
        event_modes = events_act.view_mode.split(",")
        self.assertIn("gantt", event_modes)
        self.assertIn("map", event_modes)

        gantt_view = self.env.ref("event_enterprise.event_view_gantt")
        self.assertEqual(gantt_view.type, "gantt")
        self.assertIn('default_group_by="address_id"', gantt_view.arch)
        self.assertIn('default_scale="year"', gantt_view.arch)
        self.assertIn('plan="0"', gantt_view.arch)
        self.assertIn('color="stage_id"', gantt_view.arch)

        loaded_gantt = self.env["event.event"].get_view(view_id=gantt_view.id, view_type="gantt")
        self.assertIn("popover-body", loaded_gantt["arch"])

        map_view = self.env.ref("event_enterprise.event_event_view_map")
        self.assertEqual(map_view.type, "map")
        self.assertIn('res_partner="address_id"', map_view.arch)
        self.assertIn('hide_name="1"', map_view.arch)
        loaded_map = self.env["event.event"].get_view(view_id=map_view.id, view_type="map")
        self.assertIn('string="Venue"', loaded_map["arch"])

    def test_registration_actions_include_backward_churn_cohort(self):
        for xmlid in ("event.action_registration", "event.act_event_registration_from_event"):
            action = self.env.ref(xmlid)
            self.assertIn("cohort", action.view_mode.split(","))

        cohort_view = self.env.ref("event_enterprise.event_registration_view_cohort")
        self.assertEqual(cohort_view.type, "cohort")
        self.assertIn('date_start="event_begin_date"', cohort_view.arch)
        self.assertIn('date_stop="create_date"', cohort_view.arch)
        self.assertIn('mode="churn"', cohort_view.arch)
        self.assertIn('timeline="backward"', cohort_view.arch)
        self.assertIn('interval="day"', cohort_view.arch)

        loaded = self.env["event.registration"].get_view(view_id=cohort_view.id, view_type="cohort")
        self.assertIn('string="Attendees"', loaded["arch"])

    def test_exact_action_view_modes_and_views_bundle_load(self):
        events_action = self.env.ref("event.action_event_view")
        self.assertEqual(
            events_action.view_mode,
            "kanban,calendar,list,gantt,form,pivot,graph,map,activity",
        )
        reg_global = self.env.ref("event.action_registration")
        self.assertEqual(reg_global.view_mode, "graph,pivot,kanban,list,cohort,form")
        reg_scoped = self.env.ref("event.act_event_registration_from_event")
        self.assertEqual(reg_scoped.view_mode, "list,kanban,form,calendar,graph,cohort")

        event_bundle = self.env["event.event"].get_views(
            views=[(False, "gantt"), (False, "map")],
            options={"action_id": events_action.id},
        )
        self.assertIn("gantt", event_bundle["views"])
        self.assertIn("map", event_bundle["views"])
        self.assertIn('data-icon="east"', event_bundle["views"]["gantt"]["arch"])
        self.assertIn('hide_name="1"', event_bundle["views"]["map"]["arch"])
        self.assertIn('res_partner="address_id"', event_bundle["views"]["map"]["arch"])

        reg_bundle = self.env["event.registration"].get_views(
            views=[(False, "cohort")],
            options={"action_id": reg_scoped.id},
        )
        self.assertIn("cohort", reg_bundle["views"])
        self.assertIn('sample="1"', reg_bundle["views"]["cohort"]["arch"])

    def test_track_gantt_action_remains_isolated(self):
        track_gantt = self.env.ref(
            "website_event_track_gantt.event_track_view_gantt",
            raise_if_not_found=False,
        )
        if not track_gantt:
            return
        self.assertEqual(track_gantt.model, "event.track")
        self.assertEqual(track_gantt.type, "gantt")
        event_gantt = self.env.ref("event_enterprise.event_view_gantt")
        self.assertNotEqual(track_gantt.id, event_gantt.id)
        self.assertEqual(event_gantt.model, "event.event")
