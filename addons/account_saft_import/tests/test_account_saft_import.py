# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools import BinaryBytes

SAFT_XML = """
<?xml version="1.0" encoding="UTF-8"?>
<AuditFile xmlns="urn:OECD:StandardAuditFile-Tax:PT_1.04_01">
  <Header>
    <AuditFileVersion>1.04_01</AuditFileVersion>
    <CompanyID>509442752</CompanyID>
    <DefaultCurrencyCode> EUR </DefaultCurrencyCode>
    <SelectionStartDate>2026-01-01</SelectionStartDate>
    <SelectionEndDate>2026-12-31</SelectionEndDate>
  </Header>
  <MasterFiles>
    <GeneralLedgerAccounts>
      <Account>
        <AccountID>990100</AccountID>
        <AccountDescription>SAF-T Bank</AccountDescription>
        <AccountType>Bank</AccountType>
        <OpeningDebitBalance>500.00</OpeningDebitBalance>
        <OpeningCreditBalance>0.00</OpeningCreditBalance>
      </Account>
      <Account>
        <AccountID>990200</AccountID>
        <AccountDescription>SAF-T Sales</AccountDescription>
        <AccountType> Income </AccountType>
        <OpeningDebitBalance> 0.00 </OpeningDebitBalance>
        <OpeningCreditBalance> 500.00 </OpeningCreditBalance>
      </Account>
      <Account>
        <AccountID>990300</AccountID>
        <AccountDescription>SAF-T Expense</AccountDescription>
        <AccountType> Expense </AccountType>
        <OpeningDebitBalance> 0.00 </OpeningDebitBalance>
        <OpeningCreditBalance>0.00</OpeningCreditBalance>
      </Account>
    </GeneralLedgerAccounts>
    <Customers>
      <Customer>
        <CustomerID>C001</CustomerID>
        <Name>Customer One</Name>
        <TaxRegistrationNumber>FR40303265045</TaxRegistrationNumber>
        <City>Lisbon</City>
        <PostalCode>1000-001</PostalCode>
        <Country>PT</Country>
      </Customer>
    </Customers>
    <Suppliers>
      <Supplier>
        <SupplierID>S001</SupplierID>
        <Name>Supplier One</Name>
        <TaxRegistrationNumber> BE0477472701 </TaxRegistrationNumber>
        <City>Porto</City>
        <PostalCode>4000-001</PostalCode>
        <Country>PT</Country>
      </Supplier>
    </Suppliers>
    <TaxTable>
      <Tax>
        <TaxCode>T1</TaxCode>
        <TaxDescription>SAF-T VAT 23</TaxDescription>
        <TaxPercentage>23.00</TaxPercentage>
        <TaxType>Sales</TaxType>
      </Tax>
    </TaxTable>
  </MasterFiles>
  <GeneralLedgerEntries>
    <Journal>
      <JournalID>SAFJ1</JournalID>
      <Description>SAF-T Journal</Description>
      <Type>General</Type>
      <Transaction>
        <TransactionID>TX1</TransactionID>
        <TransactionDate>2026-02-01</TransactionDate>
        <Description>Capital entry</Description>
        <Lines>
          <Line>
            <RecordID>L1</RecordID>
            <AccountID>990100</AccountID>
            <Description>Bank debit</Description>
            <DebitAmount> 1000.00 </DebitAmount>
            <CreditAmount>0.00</CreditAmount>
          </Line>
          <Line>
            <RecordID>L2</RecordID>
            <AccountID>990200</AccountID>
            <Description>Sales credit</Description>
            <DebitAmount>0.00</DebitAmount>
            <CreditAmount>1000.00</CreditAmount>
          </Line>
        </Lines>
      </Transaction>
      <Transaction>
        <TransactionID>TX2</TransactionID>
        <TransactionDate>2026-03-15</TransactionDate>
        <Description>Expense entry</Description>
        <CustomerID>C001</CustomerID>
        <Lines>
          <Line>
            <RecordID>L3</RecordID>
            <AccountID>990300</AccountID>
            <Description>Expense debit</Description>
            <DebitAmount>100.00</DebitAmount>
            <CreditAmount>0.00</CreditAmount>
          </Line>
          <Line>
            <RecordID>L4</RecordID>
            <AccountID>990100</AccountID>
            <Description>Bank credit</Description>
            <DebitAmount>0.00</DebitAmount>
            <CreditAmount>100.00</CreditAmount>
          </Line>
        </Lines>
      </Transaction>
    </Journal>
  </GeneralLedgerEntries>
</AuditFile>

"""


@tagged("post_install", "-at_install")
class TestAccountSaftImport(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref("base.EUR").active = True
        cls.company = cls.env["res.company"].create(
            {
                "name": "SAF-T Import Lda",
                "country_id": cls.env.ref("base.pt").id,
                "currency_id": cls.env.ref("base.EUR").id,
                "vat": False,
            }
        )
        admin = cls.env.ref("base.user_admin").sudo()
        admin.write({"company_ids": [Command.link(cls.company.id)]})
        cls.env["account.chart.template"].try_loading(
            "generic_coa", company=cls.company, install_demo=False
        )
        cls.company.write(
            {
                "account_fiscal_country_id": cls.env.ref("base.pt").id,
                "currency_id": cls.env.ref("base.EUR").id,
            }
        )
        cls.env.user.sudo().write({"company_ids": [Command.link(cls.company.id)]})
        cls.env = cls.env(context={**cls.env.context, "allowed_company_ids": [cls.company.id]})

    def _wizard(self, xml_content=SAFT_XML, opening=True):
        return self.env["account.saft.import.wizard"].create(
            {
                "attachment_id": BinaryBytes(xml_content.encode("utf-8")),
                "attachment_name": "saft.xml",
                "company_id": self.company.id,
                "import_opening_balance": opening,
            }
        )

    def test_01_import_creates_master_data_moves_and_summary(self):
        wizard = self._wizard()
        data = wizard._get_data()
        self.assertEqual(data["version"], "1.04_01")
        self.assertIn("990100", data["accounts"])
        self.assertIn("customer:C001", data["partners"])
        self.assertIn("supplier:S001", data["partners"])
        self.assertIn("T1", data["taxes"])
        self.assertIn("SAFJ1", data["journals"])
        self.assertEqual(len(data["moves"]), 2)
        action = wizard.action_import()
        self.assertEqual(action["res_model"], "account.import.summary")
        summary = self.env["account.import.summary"].browse(action["res_id"])
        self.assertTrue(summary.exists())
        accounts = (
            self.env["account.account"]
            .with_company(self.company)
            .search(
                [
                    ("code", "in", ["990100", "990200", "990300"]),
                    ("company_ids", "in", [self.company.id]),
                ]
            )
        )
        self.assertEqual(len(accounts), 3)
        self.assertEqual(summary.import_summary_account_ids, accounts)
        partners = self.env["res.partner"].search(
            [("name", "in", ["Customer One", "Supplier One"])]
        )
        self.assertEqual(len(partners), 2)
        self.assertEqual(summary.import_summary_partner_ids, partners)
        tax = (
            self.env["account.tax"]
            .with_company(self.company)
            .search([("name", "=", "SAF-T VAT 23"), ("company_id", "=", self.company.id)])
        )
        self.assertEqual(len(tax), 1)
        self.assertEqual(summary.import_summary_tax_ids, tax)
        journal = (
            self.env["account.journal"]
            .with_company(self.company)
            .search([("company_id", "=", self.company.id), ("name", "=", "SAF-T Journal")])
        )
        self.assertEqual(len(journal), 1)
        self.assertEqual(summary.import_summary_journal_ids, journal)
        moves = summary.import_summary_move_ids
        self.assertEqual(3, len(moves))
        self.assertTrue(all(move.state == "draft" for move in moves))
        self.assertEqual(
            sorted(move.ref for move in moves),
            ["SAF-T Opening Balance", "TX1", "TX2"],
        )
        opening = moves.filtered(lambda m: m.ref == "SAF-T Opening Balance")
        self.assertEqual(str(opening.date), "2025-12-31")
        self.assertAlmostEqual(sum(opening.line_ids.mapped("balance")), 0.0, places=2)
        tx1 = moves.filtered(lambda m: m.ref == "TX1")
        self.assertEqual(str(tx1.date), "2026-02-01")
        self.assertEqual(tx1.journal_id, journal)
        self.assertIn("3 accounts imported", summary.import_summary_len_accounts)
        self.assertIn("3 moves imported", summary.import_summary_len_moves)
        self.assertTrue(summary.import_summary_have_data)
        self.assertEqual(summary.action_open_account_view()["res_model"], "account.account")
        self.assertEqual(summary.action_open_move_view()["res_model"], "account.move")
        self.assertEqual(summary.action_open_partner_view()["res_model"], "res.partner")
        self.assertEqual(summary.action_open_journal_view()["res_model"], "account.journal")
        self.assertEqual(summary.action_open_tax_view()["res_model"], "account.tax")

    def test_02_import_without_opening_balance(self):
        wizard = self._wizard(opening=False)
        action = wizard.action_import()
        summary = self.env["account.import.summary"].browse(action["res_id"])
        self.assertEqual(len(summary.import_summary_move_ids), 2)
        self.assertFalse(
            summary.import_summary_move_ids.filtered(lambda m: m.ref == "SAF-T Opening Balance")
        )

    def test_03_malformed_and_unsupported_xml(self):
        with self.assertRaises(UserError):
            self._wizard("<AuditFile><Header></AuditFile>").action_import()
        with self.assertRaises(UserError):
            self._wizard("<SomethingElse/>").action_import()
        with self.assertRaises(UserError):
            self._wizard(
                "<AuditFile><Header><AuditFileVersion>1.0</AuditFileVersion></Header></AuditFile>"
            ).action_import()

    def test_04_company_action_and_jurisdiction(self):
        action = self.company.account_saft_import_action()
        self.assertEqual(action["res_model"], "account.saft.import.wizard")
        self.assertEqual("new", action["target"])
        self.assertTrue(self.company.is_saft_import_available())
        self.company.write(
            {
                "country_id": self.env.ref("base.us").id,
                "account_fiscal_country_id": self.env.ref("base.us").id,
            }
        )
        self.assertFalse(self.company.is_saft_import_available())

    def test_05_namespace_agnostic_preparation(self):
        wizard = self._wizard()
        tree = wizard._get_cleaned_namespace(SAFT_XML.encode("utf-8"))
        self.assertEqual(wizard._get_saft_version(tree), "1.04_01")
        self.assertEqual(wizard._get_account_code(tree.find(".//Account")), "990100")
        prefixed = SAFT_XML.replace(
            '<AuditFile xmlns="urn:OECD:StandardAuditFile-Tax:PT_1.04_01">',
            '<saft:AuditFile xmlns:saft="urn:OECD:StandardAuditFile-Tax:PT_1.04_01">',
        ).replace("</AuditFile>", "</saft:AuditFile>")
        wizard2 = self._wizard(prefixed, opening=False)
        data = wizard2._get_data()
        self.assertEqual(data["version"], "1.04_01")
        self.assertIn("990100", data["accounts"])
