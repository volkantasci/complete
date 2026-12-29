# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.tools.safe_eval import safe_eval


@tagged("post_install", "-at_install")
class TestMaintenanceEnterprise(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.team = cls.env["maintenance.team"].create({"name": "Planning Team"})
        cls.eq_a = cls.env["maintenance.equipment"].create(
            {"name": "Compressor A", "maintenance_team_id": cls.team.id}
        )
        cls.eq_b = cls.env["maintenance.equipment"].create(
            {"name": "Compressor B", "maintenance_team_id": cls.team.id}
        )
        cls.start = datetime(2027, 3, 1, 9, 0)
        cls.request = cls.env["maintenance.request"].create(
            {
                "name": "Quarterly lubrication",
                "equipment_id": cls.eq_a.id,
                "maintenance_team_id": cls.team.id,
                "schedule_date": cls.start,
                "schedule_end": cls.start + timedelta(hours=1),
            }
        )

    def test_gantt_view_and_action_configuration(self):
        action = self.env.ref(
            "maintenance_enterprise.maintenance_request_action_view_gantt_equipment"
        )
        self.assertEqual(action.res_model, "maintenance.request")
        self.assertEqual(action.path, "maintenance-requests-planning-by-equipment")
        self.assertIn("gantt", action.view_mode.split(","))
        ctx = safe_eval(action.context)
        self.assertEqual(ctx.get("search_default_todo"), 1)
        self.assertEqual(ctx.get("search_default_groupby_equipment_id"), 1)

        menu = self.env.ref(
            "maintenance_enterprise.maintenance_request_menu_planning_by_equipment"
        )
        self.assertEqual(menu.action, action)
        group_xmlids = set(menu.group_ids.get_external_id().values())
        self.assertIn("maintenance.group_equipment_manager", group_xmlids)

        arch = self.env["maintenance.request"].get_view(
            view_id=self.env.ref("maintenance_enterprise.maintenance_request_view_gantt").id,
            view_type="gantt",
        )["arch"]
        for expected in (
            'date_start="schedule_date"',
            'date_stop="schedule_end"',
            'default_scale="month"',
            'js_class="maintenance_request_gantt"',
            'color="equipment_id"',
            'cell_create="1"',
            'total_row="1"',
            'card_id="maintenance.hr_equipment_request_view_card"',
        ):
            self.assertIn(expected, arch)
        self.assertIn('name="equipment_id"', arch)
        self.assertIn('name="state"', arch)

        search = self.env.ref(
            "maintenance_enterprise.maintenance_request_view_search_inherit_enterprise"
        )
        base_search = self.env.ref("maintenance.hr_equipment_request_view_search")
        self.assertEqual(search.inherit_id, base_search)
        self.assertIn("groupby_equipment_id", search.arch)
        self.assertIn("group_by': 'equipment_id'", search.arch)

        # The base Open filter and the added Equipment grouping are both loadable.
        search_arch = self.env["maintenance.request"].get_view(
            view_id=search.id, view_type="search"
        )["arch"]
        self.assertIn('name="todo"', search_arch)
        self.assertIn('name="groupby_equipment_id"', search_arch)

    def test_gantt_data_lists_request_under_equipment(self):
        data = self.env["maintenance.request"].get_gantt_data(
            domain=[("id", "=", self.request.id)],
            groupby=["equipment_id"],
            read_specification={"name": {}, "equipment_id": {}},
        )
        groups = {g["equipment_id"][0]: g for g in data["groups"] if g.get("equipment_id")}
        self.assertIn(self.eq_a.id, groups)
        self.assertIn(self.request.id, groups[self.eq_a.id]["__record_ids"])
        self.assertEqual(data["records"][0]["id"], self.request.id)
        # Every equipment gets a row, even equipment without any request.
        self.assertIn(self.eq_b.id, groups)

    def test_date_only_reschedule_allowed_and_equipment_guard(self):
        new_start = datetime(2027, 3, 8, 9, 0)
        new_end = new_start + timedelta(hours=1)
        self.request.with_context(gantt_reschedule=True).write(
            {"schedule_date": new_start, "schedule_end": new_end}
        )
        self.assertEqual(self.request.schedule_date, new_start)
        self.assertEqual(self.request.schedule_end, new_end)
        # Moving on the same equipment row keeps the equipment.
        self.assertEqual(self.request.equipment_id, self.eq_a)

        with self.assertRaises(UserError):
            self.request.with_context(gantt_reschedule=True).write(
                {"equipment_id": self.eq_b.id}
            )
        self.assertEqual(self.request.equipment_id, self.eq_a)
        # A normal form write is not blocked by the Gantt-only guard.
        self.request.write({"equipment_id": self.eq_b.id})
        self.assertEqual(self.request.equipment_id, self.eq_b)
        # The guard only trips when gantt_reschedule is set in the context.
        self.request.with_context(gantt_reschedule=False).write({"equipment_id": self.eq_a.id})
        self.assertEqual(self.request.equipment_id, self.eq_a)

    def test_asset_registered_for_gantt_client_model(self):
        from odoo.modules.module import get_manifest
        from odoo.tools import file_open

        mod = self.env["ir.module.module"].search(
            [("name", "=", "maintenance_enterprise")], limit=1
        )
        self.assertEqual(mod.state, "installed")
        manifest = get_manifest("maintenance_enterprise")
        self.assertIn(
            "maintenance_enterprise/static/src/maintenance_request_gantt.js",
            manifest["assets"]["web.assets_backend"],
        )
        with file_open("maintenance_enterprise/static/src/maintenance_request_gantt.js") as fh:
            source = fh.read()
        self.assertIn("maintenance_request_gantt", source)
        self.assertIn("MaintenanceRequestGanttModel", source)
        self.assertIn("gantt_reschedule", source)
        self.assertIn("equipment_id", source)
