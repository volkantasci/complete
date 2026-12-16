# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteTrPayroll(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.pay_structure = cls.env.ref(
            "complete_l10n_tr_payroll.structure_tr_standard"
        )
        cls.param_2025 = cls.env.ref(
            "complete_l10n_tr_payroll.tr_payroll_param_2025"
        )

    def _make_employee_and_contract(
        self,
        name,
        wage,
        worker_type="normal",
        disability_degree="none",
        apply_5510=True,
        bes_enrolled=False,
        muhsgk_code="012",
    ):
        employee = self.env["hr.employee"].create(
            {
                "name": name,
                "company_id": self.company.id,
            }
        )
        contract = employee.version_ids[:1]
        if not contract:
            contract = self.env["hr.version"].create(
                {
                    "name": f"{name} Contract",
                    "employee_id": employee.id,
                    "company_id": self.company.id,
                }
            )
        contract.write(
            {
                "date_version": date(2025, 1, 1),
                "contract_date_start": date(2025, 1, 1),
                "wage": wage,
                "structure_type_id": self.pay_structure.type_id.id,
                "tr_worker_type": worker_type,
                "tr_disability_degree": disability_degree,
                "tr_apply_5510_incentive": apply_5510,
                "tr_bes_enrolled": bes_enrolled,
                "tr_muhsgk_code": muhsgk_code,
            }
        )
        return employee, contract

    def _compute_payslip(
        self,
        employee,
        contract,
        date_from,
        date_to,
        inputs=None,
        batch=None,
    ):
        vals = {
            "name": f"{employee.name} {date_from}",
            "employee_id": employee.id,
            "version_id": contract.id,
            'struct_id': self.pay_structure.id,
            "date_from": date_from,
            "date_to": date_to,
            "company_id": self.company.id,
        }
        if batch:
            vals["payslip_run_id"] = batch.id
        if inputs:
            commands = []
            for code, amount in inputs:
                rule_xmlid = (
                    "complete_l10n_tr_payroll.rule_tr_bonus_input"
                    if code == "TR_BONUS"
                    else "complete_l10n_tr_payroll.rule_tr_overtime_input"
                )
                commands.append(
                    Command.create(
                        {
                            "salary_rule_id": self.env.ref(rule_xmlid).id,
                            "amount": amount,
                        }
                    )
                )
            vals["input_line_ids"] = commands
        slip = self.env["hr.payslip"].create(vals)
        slip.compute_sheet()
        return slip

    def _line_map(self, slip):
        return {line.code: round(line.total, 2) for line in slip.line_ids}

    def test_2025_minimum_wage_zero_gv_and_dv(self):
        employee, contract = self._make_employee_and_contract(
            "Asgari Ucretli", 26005.50, muhsgk_code="011"
        )
        slip_jan = self._compute_payslip(
            employee, contract, date(2025, 1, 1), date(2025, 1, 31)
        )
        jan = self._line_map(slip_jan)
        self.assertAlmostEqual(jan["TR_BRUT"], 26005.50, places=2)
        self.assertAlmostEqual(jan["TR_SGK_ISCI"], -3640.77, places=2)
        self.assertAlmostEqual(jan["TR_ISSIZLIK_ISCI"], -260.06, places=2)
        self.assertAlmostEqual(jan["TR_GV_ODENECEK"], 0.00, places=2)
        self.assertAlmostEqual(jan["TR_DV_ODENECEK"], 0.00, places=2)
        self.assertAlmostEqual(jan["TR_NET"], 22104.67, places=2)

        dec_config = self.param_2025.to_engine_config()
        from ..models.tr_payroll_engine import compute_tr_monthly_payroll

        dec_result = compute_tr_monthly_payroll(
            config=dec_config,
            gross_wage=26005.50,
            prior_cum_gv_base=22104.67 * 11,
            month_index=12,
        )
        self.assertAlmostEqual(dec_result["gv_payable"], 0.0, places=2)
        self.assertAlmostEqual(dec_result["dv_payable"], 0.0, places=2)
        self.assertAlmostEqual(dec_result["net_wage"], 22104.67, places=2)

    def test_high_earner_sgk_ceiling_and_cumulative_brackets(self):
        employee, contract = self._make_employee_and_contract(
            "Senior Architect", 250000.00
        )
        slip_m1 = self._compute_payslip(
            employee, contract, date(2025, 1, 1), date(2025, 1, 31)
        )
        month_one = self._line_map(slip_m1)
        self.assertAlmostEqual(
            month_one["TR_SGK_MATRAH"], 195041.25, places=2
        )
        self.assertGreater(abs(month_one["TR_GV_ODENECEK"]), 0.0)
        self.assertGreater(abs(month_one["TR_DV_ODENECEK"]), 0.0)
        self.assertAlmostEqual(slip_m1.tr_prior_cum_gv_base, 0.0, places=2)
        self.assertAlmostEqual(
            slip_m1.tr_gv_base_month,
            month_one["TR_GV_MATRAH"],
            places=2,
        )

        slip_m2 = self._compute_payslip(
            employee, contract, date(2025, 2, 1), date(2025, 2, 28)
        )
        month_two = self._line_map(slip_m2)
        self.assertAlmostEqual(
            slip_m2.tr_prior_cum_gv_base,
            slip_m1.tr_gv_base_month,
            places=2,
        )
        expected_after = round(
            slip_m1.tr_gv_base_month + slip_m2.tr_gv_base_month, 2
        )
        self.assertAlmostEqual(
            slip_m2.tr_cum_gv_base_after, expected_after, places=2
        )
        self.assertGreater(
            abs(month_two["TR_GV_ODENECEK"]),
            abs(month_one["TR_GV_ODENECEK"]),
        )

    def test_retired_sgdp_disability_bes_and_incentive(self):
        retired_employee, retired_contract = self._make_employee_and_contract(
            "Retired Advisor", 60000.00, worker_type="retired"
        )
        slip_retired = self._compute_payslip(
            retired_employee,
            retired_contract,
            date(2025, 3, 1),
            date(2025, 3, 31),
        )
        retired_map = self._line_map(slip_retired)
        self.assertAlmostEqual(retired_map["TR_SGK_ISCI"], -4500.00, places=2)
        self.assertAlmostEqual(
            retired_map["TR_ISSIZLIK_ISCI"], 0.00, places=2
        )
        self.assertAlmostEqual(
            retired_map["TR_SGK_ISVEREN"], 14850.00, places=2
        )
        self.assertNotIn("TR_SGK_TESVIK", retired_map)

        disabled_employee, disabled_contract = (
            self._make_employee_and_contract(
                "Engineer BES Disability",
                50000.00,
                disability_degree="1",
                apply_5510=False,
                bes_enrolled=True,
            )
        )
        slip_disabled = self._compute_payslip(
            disabled_employee,
            disabled_contract,
            date(2025, 3, 1),
            date(2025, 3, 31),
            inputs=[("TR_BONUS", 10000.00)],
        )
        disabled_map = self._line_map(slip_disabled)
        self.assertAlmostEqual(disabled_map["TR_BRUT"], 60000.00, places=2)
        self.assertAlmostEqual(
            disabled_map["TR_ENGELLI_IND"], 9900.00, places=2
        )
        self.assertAlmostEqual(disabled_map["TR_BES"], -1800.00, places=2)
        self.assertNotIn("TR_SGK_TESVIK", disabled_map)
        self.assertAlmostEqual(
            disabled_map["TR_TOPLAM_MALIYET"], 73650.00, places=2
        )

    def test_severance_kidem_and_ihbar(self):
        employee, contract = self._make_employee_and_contract(
            "Severance Employee", 80000.00
        )
        slip = self._compute_payslip(
            employee, contract, date(2025, 1, 1), date(2025, 1, 31)
        )
        short_result = slip.compute_tr_severance_preview(
            start_date=date(2025, 1, 1),
            end_date=date(2025, 4, 1),
            gross_monthly_package=80000.00,
        )
        self.assertEqual(short_result["kidem_gross"], 0.0)
        self.assertEqual(short_result["notice_days"], 14)
        self.assertGreater(short_result["ihbar_net"], 0.0)

        long_result = slip.compute_tr_severance_preview(
            start_date=date(2021, 1, 1),
            end_date=date(2025, 1, 1),
            gross_monthly_package=80000.00,
        )
        self.assertAlmostEqual(
            long_result["kidem_capped_base"], 46655.43, places=2
        )
        self.assertGreater(long_result["kidem_gross"], 46655.43 * 3.9)
        self.assertEqual(long_result["notice_days"], 56)
        combined = round(
            long_result["kidem_net"] + long_result["ihbar_net"], 2
        )
        self.assertAlmostEqual(
            long_result["total_net_payout"], combined, places=2
        )

    def test_muhsgk_batch_bridge_and_xsd_valid_xml(self):
        self.company.write(
            {
                "vat": "1234567890",
                "tr_gib_vd_kodu": "034250",
            }
        )
        run_model = self.env["hr.payslip.run"]
        batch = run_model.create(
            {
                "name": "May 2025 Bordro",
                "date_start": date(2025, 5, 1),
                "date_end": date(2025, 5, 31),
                "structure_id": self.pay_structure.id,
                "company_id": self.company.id,
            }
        )
        first_emp, first_contract = self._make_employee_and_contract(
            "Min Wage Staff", 26005.50, muhsgk_code="011"
        )
        second_emp, second_contract = self._make_employee_and_contract(
            "Regular Staff", 90000.00, muhsgk_code="012"
        )
        first_slip = self._compute_payslip(
            first_emp,
            first_contract,
            date(2025, 5, 1),
            date(2025, 5, 31),
            batch=batch,
        )
        second_slip = self._compute_payslip(
            second_emp,
            second_contract,
            date(2025, 5, 1),
            date(2025, 5, 31),
            batch=batch,
        )
        self.assertEqual(first_slip.state, "draft")
        self.assertEqual(second_slip.state, "draft")

        action = batch.action_populate_muhsgk_declaration()
        declaration = batch.tr_declaration_id
        self.assertTrue(declaration)
        self.assertEqual(action["res_id"], declaration.id)
        self.assertEqual(declaration.declaration_type, "muhsgk")
        self.assertEqual(declaration.period_type, "aylik")
        self.assertEqual(declaration.month, "5")
        self.assertEqual(declaration.year, 2025)
        codes = set(declaration.line_ids.mapped("code"))
        self.assertEqual(codes, {"011", "012"})
        self.assertAlmostEqual(declaration.total_base, 116005.50, places=2)
        self.assertGreater(declaration.payable_tax, 0.0)
        self.assertGreater(declaration.payable_stamp_tax, 0.0)

        generated_doc = declaration
        generated_doc.action_generate_xml()
        self.assertTrue(
            generated_doc.xsd_valid,
            f"MUHSGK XSD validation failed: {generated_doc.xsd_validation_log}",
        )
        self.assertTrue(
            generated_doc.xml_filename.startswith("MUHSGK_22_2025_05_")
        )

    def test_2026_law_7566_statutory_parameters(self):
        """Verify 2026 Law 7566 parameters (9x ceiling, 21.75% employer SGK,
        2% standard 5510 incentive, 33,030 TRY minimum wage, H2 severance)."""
        param_2026 = self.env.ref(
            "complete_l10n_tr_payroll.tr_payroll_param_2026"
        )
        self.assertEqual(param_2026.year, 2026)
        self.assertAlmostEqual(param_2026.sgk_ceiling, 297270.00, places=2)

        min_employee, min_contract = self._make_employee_and_contract(
            "2026 Min Wage", 33030.00, muhsgk_code="011"
        )
        min_slip = self._compute_payslip(
            min_employee, min_contract, date(2026, 1, 1), date(2026, 1, 31)
        )
        min_map = self._line_map(min_slip)
        self.assertAlmostEqual(min_map["TR_SGK_ISCI"], -4624.20, places=2)
        self.assertAlmostEqual(
            min_map["TR_ISSIZLIK_ISCI"], -330.30, places=2
        )
        self.assertAlmostEqual(min_map["TR_GV_ODENECEK"], 0.00, places=2)
        self.assertAlmostEqual(min_map["TR_DV_ODENECEK"], 0.00, places=2)
        self.assertAlmostEqual(min_map["TR_NET"], 28075.50, places=2)
        self.assertAlmostEqual(
            min_map["TR_SGK_ISVEREN"], 7184.03, places=2
        )
        self.assertAlmostEqual(
            min_map["TR_SGK_TESVIK"], -660.60, places=2
        )
        self.assertAlmostEqual(
            min_map["TR_TOPLAM_MALIYET"], 40214.03, places=2
        )

        high_employee, high_contract = self._make_employee_and_contract(
            "2026 Director", 350000.00
        )
        high_slip = self._compute_payslip(
            high_employee, high_contract, date(2026, 1, 1), date(2026, 1, 31)
        )
        high_map = self._line_map(high_slip)
        self.assertAlmostEqual(
            high_map["TR_SGK_MATRAH"], 297270.00, places=2
        )
        self.assertAlmostEqual(
            high_map["TR_SGK_ISVEREN"], 64656.23, places=2
        )
        self.assertAlmostEqual(
            high_map["TR_SGK_TESVIK"], -5945.40, places=2
        )

        severance = high_slip.compute_tr_severance_preview(
            start_date=date(2022, 7, 1),
            end_date=date(2026, 7, 1),
            gross_monthly_package=100000.00,
        )
        self.assertAlmostEqual(
            severance["kidem_capped_base"], 73729.87, places=2
        )
