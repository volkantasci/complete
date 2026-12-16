# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from lxml import etree
from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHrPayrollIso20022(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({
            "iso20022_initiating_party_name": "ISO Test Company",
            "iso20022_orgid_id": "0123456789",
            "iso20022_orgid_issr": "BCE-KBO",
        })
        cls.eur = cls.env.ref("base.EUR")
        cls.eur.active = True
        cls.journal = cls.env["account.journal"].create({
            "name": "ISO Payroll Bank",
            "type": "bank",
            "code": "ISOB",
            "currency_id": cls.eur.id,
            "company_id": cls.company.id,
            "bank_account_id": cls.env["res.partner.bank"].create({
                "account_number": "BE68539007547034",
                "partner_id": cls.company.partner_id.id,
                "bank_bic": "GKCCBEBB",
                "company_id": cls.company.id,
            }).id,
        })
        sepa_method = cls.env.ref("account_iso20022.account_payment_method_sepa_ct")
        cls.method_line = cls.journal.outbound_payment_method_line_ids.filtered(
            lambda line: line.code == "sepa_ct"
        )[:1]
        if not cls.method_line:
            cls.method_line = cls.env["account.payment.method.line"].create({
                "payment_method_id": sepa_method.id,
                "journal_id": cls.journal.id,
            })
        cls.structure_type = cls.env["hr.payroll.structure.type"].create({
            "name": "ISO Test Structure Type",
        })
        cls.structure = cls.env["hr.payroll.structure"].create({
            "name": "ISO Test Structure",
            "type_id": cls.structure_type.id,
            "use_worked_day_lines": False,
        })
        cls.structure_type.write({"default_struct_id": cls.structure.id})
        net_category = cls.env.ref("hr_payroll.NET", raise_if_not_found=False)
        if not net_category:
            net_category = cls.env["hr.salary.rule.category"].create({
                "name": "Net Salary",
                "code": "NET",
            })
        cls.env["hr.salary.rule"].create({
            "name": "ISO Test Net Salary",
            "code": "ISO_TEST_NET",
            "struct_ids": [Command.set([cls.structure.id])],
            "category_ids": [Command.set([net_category.id])],
            "amount_select": "fix",
            "amount_fix": 1234.56,
        })

    def _make_employee(self, name, iban):
        employee = self.env["hr.employee"].create({
            "name": name,
            "company_id": self.company.id,
        })
        partner = self.env["res.partner"].create({"name": name})
        if "work_contact_id" in employee._fields:
            employee.write({"work_contact_id": partner.id})
        elif "address_home_id" in employee._fields:
            employee.write({"address_home_id": partner.id})
        self.env["res.partner.bank"].create({
            "account_number": iban,
            "partner_id": partner.id,
            "company_id": self.company.id,
        })
        return employee

    def _make_version_and_payslip(self, employee):
        version = self.env["hr.version"].create({
            "name": "ISO Test Version",
            "employee_id": employee.id,
            "company_id": self.company.id,
            "date_version": date(2025, 1, 1),
            "contract_date_start": date(2025, 1, 1),
            "wage": 1234.56,
            "structure_type_id": self.structure_type.id,
        })
        run = self.env["hr.payslip.run"].create({
            "name": "ISO Test Pay Run",
            "date_start": date(2025, 1, 1),
            "date_end": date(2025, 1, 31),
            "structure_id": self.structure.id,
            "company_id": self.company.id,
        })
        slip = self.env["hr.payslip"].create({
            "employee_id": employee.id,
            "version_id": version.id,
            "struct_id": self.structure.id,
            "date_from": date(2025, 1, 1),
            "date_to": date(2025, 1, 31),
            "company_id": self.company.id,
            "payslip_run_id": run.id,
        })
        slip.compute_sheet()
        slip.write({"state": "validated"})
        return run, slip

    def _make_sepa_wizard(self, run, slip):
        wizard_model = self.env["hr.payroll.payment.report.wizard"]
        vals = {
            "journal_id": self.journal.id,
            "payment_method_line_id": self.method_line.id,
            "sepa_priority": "std",
        }
        optional = {
            "payslip_run_id": run.id,
            "effective_date": date(2025, 1, 31),
            "include_unpaid": True,
            "export_format": "sepa",
        }
        for name, value in optional.items():
            if name in wizard_model._fields:
                vals[name] = value
        wizard = wizard_model.with_context(
            default_payslip_ids=[(6, 0, [slip.id])],
            default_payslip_run_id=run.id,
        ).create(vals)
        if "payslip_ids" in wizard._fields and not wizard.payslip_ids:
            field = wizard._fields["payslip_ids"]
            if not field.compute:
                wizard.write({"payslip_ids": [Command.set([slip.id])]})
        return wizard

    def test_wizard_contract_fields(self):
        wizard_fields = self.env["hr.payroll.payment.report.wizard"]._fields
        for field_name in (
            "export_format",
            "journal_id",
            "sepa_priority",
            "payment_method_line_id",
        ):
            self.assertIn(field_name, wizard_fields)
        selection = dict(wizard_fields["export_format"].selection)
        self.assertIn("sepa", selection)

    def test_invalid_iban_employees_detection(self):
        valid_employee = self._make_employee("Valid IBAN", "FR7630006000011234567890189")
        invalid_employee = self._make_employee("Invalid IBAN", "NOTANIBAN")
        data = [
            {"employee": valid_employee, "iban": "FR7630006000011234567890189"},
            {"employee": invalid_employee, "iban": "NOTANIBAN"},
        ]
        invalid_ids = self.env["hr.employee"]._get_invalid_iban_employee_ids(data)
        self.assertIn(invalid_employee.id, invalid_ids)
        self.assertNotIn(valid_employee.id, invalid_ids)

    def test_sepa_binary_contains_sala_and_uetr(self):
        employee = self._make_employee("SEPA Employee", "FR7630006000011234567890189")
        run, slip = self._make_version_and_payslip(employee)
        self.assertAlmostEqual(slip.net_wage, 1234.56, places=2)
        wizard = self._make_sepa_wizard(run, slip)
        xml_bytes = wizard._create_sepa_binary()
        root = etree.fromstring(xml_bytes)
        namespace = {"d": root.nsmap[None]}
        category = root.find(".//d:PmtTpInf/d:CtgyPurp/d:Cd", namespace)
        self.assertIsNotNone(category)
        self.assertEqual(category.text, "SALA")
        self.assertTrue(slip.iso20022_uetr)
        uetr = root.find(".//d:PmtId/d:UETR", namespace)
        self.assertIsNotNone(uetr)
        self.assertEqual(uetr.text, slip.iso20022_uetr)
        amount = root.find(".//d:CdtTrfTxInf/d:Amt/d:InstdAmt", namespace)
        self.assertIsNotNone(amount)
        self.assertEqual(amount.text, "1234.56")
        self.assertTrue(
            self.journal.validate_iso20022_xml(
                xml_bytes,
                self.method_line.code,
                self.method_line.sepa_pain_version,
            )
        )

    def test_generate_payment_report_attaches_file(self):
        employee = self._make_employee("Report Employee", "FR7630006000011234567890189")
        run, slip = self._make_version_and_payslip(employee)
        wizard = self._make_sepa_wizard(run, slip)
        wizard.generate_payment_report()
        self.assertTrue(wizard.payment_report)
        self.assertTrue(wizard.payment_report_filename.endswith(".xml"))
        self.assertEqual(run.payment_report_filename, wizard.payment_report_filename)
        self.assertTrue(run.payment_report)
        self.assertTrue(slip.payment_report)
