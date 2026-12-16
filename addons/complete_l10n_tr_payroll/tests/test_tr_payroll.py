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
        cls.structure = cls.env.ref("complete_l10n_tr_payroll.structure_tr_standard")
        cls.param_2025 = cls.env.ref("complete_l10n_tr_payroll.tr_payroll_param_2025")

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
                "structure_type_id": self.structure.type_id.id,
                "tr_worker_type": worker_type,
                "tr_disability_degree": disability_degree,
                "tr_apply_5510_incentive": apply_5510,
                "tr_bes_enrolled": bes_enrolled,
                "tr_muhsgk_code": muhsgk_code,
            }
        )
        return employee, contract

    def _compute_payslip(self, employee, contract, date_from, date_to, inputs=None, batch=None):
        vals = {
            "name": f"{employee.name} {date_from}",
            "employee_id": employee.id,
            "version_id": contract.id,
            "struct_id": self.structure.id,
            "date_from": date_from,
            "date_to": date_to,
            "company_id": self.company.id,
        }
        if batch:
            vals["payslip_run_id"] = batch.id
        if inputs:
            vals["input_line_ids"] = [
                Command.create(
                    {
                        "salary_rule_id": self.env.ref(
                            "complete_l10n_tr_payroll.rule_tr_bonus_input"
                            if code == "TR_BONUS"
                            else "complete_l10n_tr_payroll.rule_tr_overtime_input"
                        ).id,
                        "amount": amount,
                    }
                )
                for code, amount in inputs
            ]
        slip = self.env["hr.payslip"].create(vals)
        slip.compute_sheet()
        return slip

    def _line_map(self, slip):
        return {ln.code: round(ln.total, 2) for ln in slip.line_ids}

    def test_2025_minimum_wage_zero_gv_and_dv(self):
        emp, contract = self._make_employee_and_contract(
            "Asgari Ucretli", 26005.50, muhsgk_code="011"
        )
        # Month 1 (Jan 2025)
        slip_jan = self._compute_payslip(emp, contract, date(2025, 1, 1), date(2025, 1, 31))
        jan = self._line_map(slip_jan)
        self.assertAlmostEqual(jan["TR_BRUT"], 26005.50, places=2)
        self.assertAlmostEqual(jan["TR_SGK_ISCI"], -3640.77, places=2)
        self.assertAlmostEqual(jan["TR_ISSIZLIK_ISCI"], -260.06, places=2)
        self.assertAlmostEqual(jan["TR_GV_ODENECEK"], 0.00, places=2)
        self.assertAlmostEqual(jan["TR_DV_ODENECEK"], 0.00, places=2)
        self.assertAlmostEqual(jan["TR_NET"], 22104.67, places=2)

        # Month 12 (Dec 2025) with 11 prior months of cumulative minimum-wage GV base
        dec_cfg = self.param_2025.to_engine_config()
        from ..models.tr_payroll_engine import compute_tr_monthly_payroll

        dec_res = compute_tr_monthly_payroll(
            config=dec_cfg,
            gross_wage=26005.50,
            prior_cum_gv_base=22104.67 * 11,
            month_index=12,
        )
        self.assertAlmostEqual(dec_res["gv_payable"], 0.0, places=2)
        self.assertAlmostEqual(dec_res["dv_payable"], 0.0, places=2)
        self.assertAlmostEqual(dec_res["net_wage"], 22104.67, places=2)

    def test_high_earner_sgk_ceiling_and_cumulative_brackets(self):
        emp, contract = self._make_employee_and_contract("Senior Architect", 250000.00)
        slip_m1 = self._compute_payslip(emp, contract, date(2025, 1, 1), date(2025, 1, 31))
        m1 = self._line_map(slip_m1)
        # 2025 SGK ceiling = 26005.50 * 7.5 = 195041.25
        self.assertAlmostEqual(m1["TR_SGK_MATRAH"], 195041.25, places=2)
        self.assertGreater(abs(m1["TR_GV_ODENECEK"]), 0.0)
        self.assertGreater(abs(m1["TR_DV_ODENECEK"]), 0.0)
        self.assertAlmostEqual(slip_m1.tr_prior_cum_gv_base, 0.0, places=2)
        self.assertAlmostEqual(slip_m1.tr_gv_base_month, m1["TR_GV_MATRAH"], places=2)

        # Month 2 automatically chains prior cumulative GV base from Month 1 (verify state)
        slip_m2 = self._compute_payslip(emp, contract, date(2025, 2, 1), date(2025, 2, 28))
        m2 = self._line_map(slip_m2)
        self.assertAlmostEqual(slip_m2.tr_prior_cum_gv_base, slip_m1.tr_gv_base_month, places=2)
        self.assertAlmostEqual(
            slip_m2.tr_cum_gv_base_after,
            round(slip_m1.tr_gv_base_month + slip_m2.tr_gv_base_month, 2),
            places=2,
        )
        # Higher cumulative bracket in Month 2 yields higher payable income tax than Month 1
        self.assertGreater(abs(m2["TR_GV_ODENECEK"]), abs(m1["TR_GV_ODENECEK"]))

    def test_retired_sgdp_disability_bes_and_incentive(self):
        emp_ret, con_ret = self._make_employee_and_contract(
            "Retired Advisor", 60000.00, worker_type="retired"
        )
        slip_ret = self._compute_payslip(emp_ret, con_ret, date(2025, 3, 1), date(2025, 3, 31))
        ret = self._line_map(slip_ret)
        self.assertAlmostEqual(ret["TR_SGK_ISCI"], -4500.00, places=2)  # 7.5%
        self.assertAlmostEqual(ret["TR_ISSIZLIK_ISCI"], 0.00, places=2)
        self.assertAlmostEqual(ret["TR_SGK_ISVEREN"], 14850.00, places=2)  # 24.75%
        self.assertNotIn("TR_SGK_TESVIK", ret)

        emp_dis, con_dis = self._make_employee_and_contract(
            "Engineer BES Disability",
            50000.00,
            disability_degree="1",
            apply_5510=False,
            bes_enrolled=True,
        )
        slip_dis = self._compute_payslip(
            emp_dis,
            con_dis,
            date(2025, 3, 1),
            date(2025, 3, 31),
            inputs=[("TR_BONUS", 10000.00)],
        )
        dis = self._line_map(slip_dis)
        self.assertAlmostEqual(dis["TR_BRUT"], 60000.00, places=2)
        self.assertAlmostEqual(dis["TR_ENGELLI_IND"], 9900.00, places=2)
        self.assertAlmostEqual(dis["TR_BES"], -1800.00, places=2)  # 3% of 60,000
        self.assertNotIn("TR_SGK_TESVIK", dis)
        # Total employer cost without 5510 incentive = 60,000 + 20.75% + 2% = 73,650
        self.assertAlmostEqual(dis["TR_TOPLAM_MALIYET"], 73650.00, places=2)

    def test_severance_kidem_and_ihbar(self):
        emp, contract = self._make_employee_and_contract("Severance Employee", 80000.00)
        slip = self._compute_payslip(emp, contract, date(2025, 1, 1), date(2025, 1, 31))

        # Less than 1 year -> 0 Kıdem, 14-day İhbar (< 180 days)
        short = slip.compute_tr_severance_preview(
            start_date=date(2025, 1, 1),
            end_date=date(2025, 4, 1),
            gross_monthly_package=80000.00,
        )
        self.assertEqual(short["kidem_gross"], 0.0)
        self.assertEqual(short["notice_days"], 14)
        self.assertGreater(short["ihbar_net"], 0.0)

        # > 3 years -> Kıdem capped at 46,655.43/year, 56-day İhbar
        long_res = slip.compute_tr_severance_preview(
            start_date=date(2021, 1, 1),
            end_date=date(2025, 1, 1),
            gross_monthly_package=80000.00,
        )
        self.assertAlmostEqual(long_res["kidem_capped_base"], 46655.43, places=2)
        self.assertGreater(long_res["kidem_gross"], 46655.43 * 3.9)
        self.assertEqual(long_res["notice_days"], 56)
        self.assertAlmostEqual(
            long_res["total_net_payout"],
            round(long_res["kidem_net"] + long_res["ihbar_net"], 2),
            places=2,
        )

    def test_muhsgk_batch_bridge_and_xsd_valid_xml(self):
        # Configure company with valid VKN & 6-digit GİB Tax Office code
        self.company.write(
            {
                "vat": "1234567890",
                "tr_gib_vd_kodu": "034250",
            }
        )
        batch = self.env["hr.payslip.run"].create(
            {
                "name": "May 2025 Bordro",
                "date_start": date(2025, 5, 1),
                "date_end": date(2025, 5, 31),
                "structure_id": self.structure.id,
                "company_id": self.company.id,
            }
        )
        e1, c1 = self._make_employee_and_contract("Min Wage Staff", 26005.50, muhsgk_code="011")
        e2, c2 = self._make_employee_and_contract("Regular Staff", 90000.00, muhsgk_code="012")
        s1 = self._compute_payslip(e1, c1, date(2025, 5, 1), date(2025, 5, 31), batch=batch)
        s2 = self._compute_payslip(e2, c2, date(2025, 5, 1), date(2025, 5, 31), batch=batch)
        self.assertEqual(s1.state, "draft")
        self.assertEqual(s2.state, "draft")

        action = batch.action_populate_muhsgk_declaration()
        decl = batch.tr_declaration_id
        self.assertTrue(decl)
        self.assertEqual(action["res_id"], decl.id)
        self.assertEqual(decl.declaration_type, "muhsgk")
        self.assertEqual(decl.period_type, "aylik")
        self.assertEqual(decl.month, "5")
        self.assertEqual(decl.year, 2025)
        codes = set(decl.line_ids.mapped("code"))
        self.assertEqual(codes, {"011", "012"})
        self.assertAlmostEqual(decl.total_base, 116005.50, places=2)
        self.assertGreater(decl.payable_tax, 0.0)
        self.assertGreater(decl.payable_stamp_tax, 0.0)

        # Generate GİB MUHSGK_22 XML and verify XSD validity!
        decl.action_generate_xml()
        self.assertTrue(decl.xsd_valid, f"MUHSGK XSD validation failed: {decl.xsd_validation_log}")
        self.assertTrue(decl.xml_filename.startswith("MUHSGK_22_2025_05_"))

    def test_2026_law_7566_statutory_parameters(self):
        """Verify 2026 Official Gazette / Law 7566 payroll parameters (9x ceiling, 21.75%
        employer SGK, 2% standard 5510 incentive, 33,030 TRY min wage, H2 severance ceiling)."""
        param_2026 = self.env.ref("complete_l10n_tr_payroll.tr_payroll_param_2026")
        self.assertEqual(param_2026.year, 2026)
        self.assertAlmostEqual(param_2026.sgk_ceiling, 297270.00, places=2)

        # 2026 minimum wage: 33,030.00 gross -> 28,075.50 net, zero GV/DV, 40,214.03 employer cost
        emp_min, con_min = self._make_employee_and_contract(
            "2026 Min Wage", 33030.00, muhsgk_code="011"
        )
        slip_min = self._compute_payslip(emp_min, con_min, date(2026, 1, 1), date(2026, 1, 31))
        m_min = self._line_map(slip_min)
        self.assertAlmostEqual(m_min["TR_SGK_ISCI"], -4624.20, places=2)
        self.assertAlmostEqual(m_min["TR_ISSIZLIK_ISCI"], -330.30, places=2)
        self.assertAlmostEqual(m_min["TR_GV_ODENECEK"], 0.00, places=2)
        self.assertAlmostEqual(m_min["TR_DV_ODENECEK"], 0.00, places=2)
        self.assertAlmostEqual(m_min["TR_NET"], 28075.50, places=2)
        self.assertAlmostEqual(m_min["TR_SGK_ISVEREN"], 7184.03, places=2)
        self.assertAlmostEqual(m_min["TR_SGK_TESVIK"], -660.60, places=2)
        self.assertAlmostEqual(m_min["TR_TOPLAM_MALIYET"], 40214.03, places=2)

        # High earner capped at 2026 9x SGK ceiling (297,270.00 TRY)
        emp_hi, con_hi = self._make_employee_and_contract("2026 Director", 350000.00)
        slip_hi = self._compute_payslip(emp_hi, con_hi, date(2026, 1, 1), date(2026, 1, 31))
        m_hi = self._line_map(slip_hi)
        self.assertAlmostEqual(m_hi["TR_SGK_MATRAH"], 297270.00, places=2)
        self.assertAlmostEqual(m_hi["TR_SGK_ISVEREN"], 64656.23, places=2)
        self.assertAlmostEqual(m_hi["TR_SGK_TESVIK"], -5945.40, places=2)

        # H2 2026 Kıdem severance ceiling (73,729.87 TRY)
        sev = slip_hi.compute_tr_severance_preview(
            start_date=date(2022, 7, 1),
            end_date=date(2026, 7, 1),
            gross_monthly_package=100000.00,
        )
        self.assertAlmostEqual(sev["kidem_capped_base"], 73729.87, places=2)
