# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Acceptance scenarios A18, A19 and A20 of the Wave R1 ESG delta."""

from odoo import Command
from odoo.tests import tagged

from .test_esg_core import EsgCaseBase


@tagged("post_install", "-at_install")
class TestEsgDeltas(EsgCaseBase):
    def test_a18_ipcc_gas_lines_update_in_place_and_reimport_is_idempotent(self):
        ipcc = self.co_env.ref("esg.esg_database_ipcc")
        co2 = self.co_env.ref("esg.esg_gas_co2")
        ch4 = self.co_env.ref("esg.esg_gas_ch4")
        source = self.co_env.ref("esg.esg_emission_source_direct_1")
        factor_a = self.co_env["esg.emission.factor"].create(
            {
                "name": "IPCC Heating",
                "code": "IPCC-HEAT",
                "database_id": ipcc.id,
                "source_id": source.id,
                "gas_line_ids": [
                    Command.create({"gas_id": co2.id, "quantity": 1.0}),
                    Command.create({"gas_id": ch4.id, "quantity": 0.5}),
                ],
            }
        )
        factor_b = self.co_env["esg.emission.factor"].create(
            {
                "name": "IPCC Power",
                "code": "IPCC-POWER",
                "database_id": ipcc.id,
                "source_id": source.id,
            }
        )
        factor_other = self._factor("Untouched Factor", "esg.esg_emission_source_direct_1")
        first_line_id = factor_a.gas_line_ids[0].id
        payload = (
            "code,name,gas,quantity\n"
            "IPCC-HEAT,IPCC Heating,ch4,2.0\n"
            "IPCC-POWER,IPCC Power,co2,3.0\n"
        )
        ipcc.action_import_factor_file(payload.encode(), "ipcc.csv")
        self.assertEqual(factor_a.gas_line_ids.ids, [first_line_id])
        self.assertEqual(factor_a.gas_line_ids.gas_id, ch4)
        self.assertAlmostEqual(factor_a.gas_line_ids.quantity, 2.0, places=6)
        self.assertAlmostEqual(factor_a.esg_emissions_value, ch4.global_warming_potential * 2.0)
        self.assertEqual(len(factor_b.gas_line_ids), 1)
        self.assertEqual(factor_b.gas_line_ids.gas_id, co2)
        self.assertAlmostEqual(factor_b.gas_line_ids.quantity, 3.0, places=6)
        self.assertEqual(len(factor_other.gas_line_ids), 1)

        # Repeating the import keeps one gas line per imported factor.
        ipcc.action_import_factor_file(payload.encode(), "ipcc.csv")
        self.assertEqual(factor_a.gas_line_ids.ids, [first_line_id])
        self.assertEqual(len(factor_b.gas_line_ids), 1)
        self.assertEqual(len(self.co_env["esg.emission.factor.line"].search([
            ("esg_emission_factor_id", "in", (factor_a | factor_b).ids)
        ])), 2)

    def test_a19_ademe_clears_gas_lines_of_refreshed_factors_only(self):
        ademe = self.co_env.ref("esg.esg_database_ademe")
        co2 = self.co_env.ref("esg.esg_gas_co2")
        ch4 = self.co_env.ref("esg.esg_gas_ch4")
        n2o = self.co_env.ref("esg.esg_gas_n2o")
        source = self.co_env.ref("esg.esg_emission_source_direct_1")
        refreshed = self.co_env["esg.emission.factor"].create(
            {
                "name": "ADEME Road",
                "code": "ADEME-ROAD",
                "database_id": ademe.id,
                "source_id": source.id,
                "gas_line_ids": [
                    Command.create({"gas_id": co2.id, "quantity": 1.0}),
                    Command.create({"gas_id": ch4.id, "quantity": 0.25}),
                ],
            }
        )
        untouched = self.co_env["esg.emission.factor"].create(
            {
                "name": "ADEME Rail",
                "code": "ADEME-RAIL",
                "database_id": ademe.id,
                "source_id": source.id,
                "gas_line_ids": [Command.create({"gas_id": n2o.id, "quantity": 0.75})],
            }
        )
        untouched_line_id = untouched.gas_line_ids.id
        payload = (
            "code,name,gas,quantity\n"
            "ADEME-ROAD,ADEME Road refreshed,n2o,0.5\n"
        )
        ademe.action_import_factor_file(payload.encode(), "ademe.csv")
        self.assertEqual(len(refreshed.gas_line_ids), 1)
        self.assertEqual(refreshed.gas_line_ids.gas_id, n2o)
        self.assertAlmostEqual(refreshed.gas_line_ids.quantity, 0.5, places=6)
        self.assertEqual(untouched.gas_line_ids.ids, [untouched_line_id])
        self.assertAlmostEqual(untouched.gas_line_ids.quantity, 0.75, places=6)

    def test_a20_date_range_widget_views_and_data(self):
        factor = self._factor(
            "Range Factor", "esg.esg_emission_source_direct_1", value=1.0
        )
        both = self._emission_for(
            factor, 1, dt="2026-11-01", date_end="2026-11-30", name="Both Dates"
        )
        start_only = self._emission_for(
            factor, 1, dt="2026-11-01", name="Start Only"
        )
        form_arch = self.env["esg.other.emission"].get_view(view_type="form")["arch"]
        list_arch = self.env["esg.other.emission"].get_view(view_type="list")["arch"]
        report_form_arch = self.env["esg.carbon.emission.report"].get_view(
            view_type="form"
        )["arch"]
        report_list_arch = self.env["esg.carbon.emission.report"].get_view(
            view_type="list"
        )["arch"]
        for arch, widget in (
            (form_arch, "esg_daterange"),
            (list_arch, "esg_list_daterange"),
            (report_form_arch, "esg_daterange"),
            (report_list_arch, "esg_list_daterange"),
        ):
            self.assertIn(f'widget="{widget}"', arch)
        self.assertTrue(both.date_end)
        self.assertFalse(start_only.date_end)
        report = self.co_env["esg.carbon.emission.report"].search([
            ("name", "=", "Both Dates")
        ])
        self.assertTrue(report)
        self.assertEqual(report.date_end, both.date_end)

