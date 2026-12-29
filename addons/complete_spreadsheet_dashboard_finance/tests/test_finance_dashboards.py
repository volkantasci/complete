# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Seed, visibility, workbook integrity and accounting formula checks for the finance dashboards."""

import json
import re

from odoo import Command, fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.tests.common import HttpCase, TransactionCase, tagged
from odoo.tools import convert_file

MODULE = "complete_spreadsheet_dashboard_finance"
DASHBOARDS = {
    "dashboard_finance_overview": {
        "name": "Finance Overview",
        "file": "finance_overview_dashboard.json",
        "sequence": 30,
    },
    "dashboard_receivables_payables": {
        "name": "Receivables and Payables",
        "file": "receivables_payables_dashboard.json",
        "sequence": 31,
    },
    "dashboard_vat_cash": {
        "name": "VAT and Cash",
        "file": "vat_cash_dashboard.json",
        "sequence": 32,
    },
}
FINANCE_GROUPS = ("account.group_account_readonly", "account.group_account_invoice")
ODOO_FUNCTIONS = {
    "ODOO.BALANCE",
    "ODOO.CREDIT",
    "ODOO.DEBIT",
    "ODOO.ACCOUNT.GROUP",
    "ODOO.RESIDUAL",
    "ODOO.PARTNER.BALANCE",
    "ODOO.FISCALYEAR.START",
    "ODOO.FISCALYEAR.END",
    "ODOO.BALANCE.TAG",
    "ODOO.LIST",
    "PIVOT",
    "_t",
}
ACCOUNT_TYPES = {
    "asset_receivable",
    "asset_cash",
    "asset_current",
    "asset_non_current",
    "asset_prepayments",
    "asset_fixed",
    "liability_payable",
    "liability_credit_card",
    "liability_current",
    "liability_non_current",
    "equity",
    "equity_unaffected",
    "equity_retained",
    "income",
    "income_other",
    "expense",
    "expense_depreciation",
    "expense_direct_cost",
    "off_balance",
}
CALL_RE = re.compile(r"\b(ODOO\.[A-Z.]+|PIVOT|_t)\s*\(")


def _formula_cells(data):
    """Yield (sheet name, cell reference, content) for every formula cell."""
    for sheet in data["sheets"]:
        for xc, cell in sheet["cells"].items():
            content = cell if isinstance(cell, str) else cell.get("content", "")
            if isinstance(content, str) and content.startswith("="):
                yield sheet["name"], xc, content


def _new_test_user(env, login, groups):
    return env["res.users"].create(
        {
            "name": login,
            "login": login,
            "email": f"{login}@example.com",
            "group_ids": [
                Command.set([env.ref("base.group_user").id] + [env.ref(g).id for g in groups])
            ],
        }
    )


@tagged("post_install", "-at_install")
class TestFinanceDashboardSeed(TransactionCase):
    def _dashboard(self, xml_name):
        return self.env.ref(f"{MODULE}.{xml_name}")

    def test_seed_records_in_finance_group_published(self):
        finance = self.env.ref("spreadsheet_dashboard.spreadsheet_dashboard_group_finance")
        seeded = self.env["spreadsheet.dashboard"]
        for xml_name, expected in DASHBOARDS.items():
            dashboard = self._dashboard(xml_name)
            seeded |= dashboard
            self.assertEqual(dashboard.name, expected["name"])
            self.assertEqual(dashboard.dashboard_group_id, finance)
            self.assertEqual(dashboard.sequence, expected["sequence"])
            self.assertTrue(dashboard.is_published)
            self.assertEqual(
                dashboard.group_ids,
                self.env["res.groups"].browse(
                    [self.env.ref(xmlid).id for xmlid in FINANCE_GROUPS]
                ),
            )
            self.assertFalse(dashboard.allowed_user_ids)
            self.assertFalse(dashboard.company_ids)
        self.assertEqual(len(seeded), len(DASHBOARDS))
        self.assertEqual(finance.published_dashboard_ids & seeded, seeded)
        # CE seeded dashboards remain in place next to the finance ones.
        self.assertTrue(self.env.ref("spreadsheet_dashboard_account.dashboard_invoicing").exists())
        warehouse = self.env.ref(
            "spreadsheet_dashboard_stock_account.spreadsheet_dashboard_warehouse_metrics",
            raise_if_not_found=False,
        )
        if self.env["ir.module.module"].search_count(
            [("name", "=", "spreadsheet_dashboard_stock_account"), ("state", "=", "installed")]
        ):
            self.assertTrue(warehouse.exists())

    def test_visibility_for_account_groups(self):
        readonly_user = _new_test_user(self.env, "fin_dash_readonly", [FINANCE_GROUPS[0]])
        invoice_user = _new_test_user(self.env, "fin_dash_invoice", [FINANCE_GROUPS[1]])
        plain_user = _new_test_user(self.env, "fin_dash_plain", [])
        manager = _new_test_user(self.env, "fin_dash_manager", ["account.group_account_manager"])
        Board = self.env["spreadsheet.dashboard"]
        ids = [self._dashboard(name).id for name in DASHBOARDS]
        for user in (readonly_user, invoice_user, manager):
            found = Board.with_user(user).search([("id", "in", ids)])
            self.assertEqual(set(found.ids), set(ids), user.login)
        self.assertFalse(Board.with_user(plain_user).search([("id", "in", ids)]))

    def test_workbooks_load_and_structure_is_valid(self):
        for xml_name in DASHBOARDS:
            dashboard = self._dashboard(xml_name)
            raw = dashboard.spreadsheet_data
            data = json.loads(raw)
            self.assertEqual(data["version"], "19.3.10")
            self.assertEqual(data["revisionId"], "START_REVISION")
            self.assertTrue(data["uniqueFigureIds"])
            self.assertEqual(data["sheets"][0]["name"], "Dashboard")
            self.assertEqual(data["sheets"][0]["id"], "dashboard_sheet_id")
            self.assertTrue(data["sheets"][0]["figures"])
            self.assertIn("locale", data["settings"])
            # The test-time data model/field validation in spreadsheet.mixin must accept the file.
            self.assertTrue(raw)
            # Formulas only use supported spreadsheet and accounting functions.
            for sheet_name, xc, content in _formula_cells(data):
                functions = set(CALL_RE.findall(content))
                if not functions:
                    # Plain arithmetic over cell references (e.g. =B6-B7) is valid too.
                    self.assertRegex(
                        content[1:],
                        r"^[0-9$A-Za-z_+\-*/().,:'! ]+$",
                        f"{xml_name}/{sheet_name}!{xc}: unexpected formula {content}",
                    )
                    continue
                self.assertLessEqual(
                    functions,
                    ODOO_FUNCTIONS,
                    f"{xml_name}/{sheet_name}!{xc}: {functions - ODOO_FUNCTIONS}",
                )
                for account_type in re.findall(r'ODOO\.ACCOUNT\.GROUP\("([a-z_]+)"\)', content):
                    self.assertIn(account_type, ACCOUNT_TYPES, f"{xml_name}!{xc}")
                for pivot_id in re.findall(r"PIVOT\((\d+)", content):
                    self.assertIn(pivot_id, data["pivots"], f"{xml_name}/{sheet_name}!{xc}")
                for list_id in re.findall(r"ODOO\.LIST\((\d+)", content):
                    self.assertIn(list_id, data["lists"], f"{xml_name}/{sheet_name}!{xc}")
            controls = next(sheet for sheet in data["sheets"] if sheet["name"] == "Controls")
            for figure in data["sheets"][0]["figures"]:
                if figure["tag"] != "chart":
                    continue
                self.assertEqual(figure["data"]["type"], "scorecard")
                for key in ("keyValue", "baseline"):
                    formula = figure["data"].get(key)
                    if not formula:
                        continue
                    match = re.fullmatch(r"=([A-Za-z]+)!([A-Z]+\d+)", formula)
                    self.assertTrue(match, f"{xml_name}: {formula}")
                    sheet_part, cell = match.groups()
                    self.assertEqual(sheet_part, "Controls")
                    self.assertIn(cell, controls["cells"], f"{xml_name}: {formula}")
                self.assertEqual(figure["data"]["chartId"], figure["id"])
            sheet_ids = {sheet["id"] for sheet in data["sheets"]}
            for figure in data["sheets"][0]["figures"]:
                for item in figure["data"].get("items", []):
                    if item["type"] == "carouselDataView":
                        self.assertIn(item["rangeData"]["_sheetId"], sheet_ids)

    def test_pivots_and_lists_use_existing_fields(self):
        from odoo.addons.spreadsheet.utils.validate_data import fields_in_spreadsheet

        for xml_name in DASHBOARDS:
            data = json.loads(self._dashboard(xml_name).spreadsheet_data)
            used = fields_in_spreadsheet(data)
            self.assertTrue(used, xml_name)
            for model_name, field_names in used.items():
                self.assertIn(model_name, self.env, f"{xml_name}: model {model_name}")
                model = self.env[model_name]
                for field_name in field_names:
                    self.assertIn(
                        field_name, model._fields, f"{xml_name}: {model_name}.{field_name} missing"
                    )
            for pivot in data["pivots"].values():
                self.assertEqual(pivot["type"], "ODOO")
                self.assertIn(pivot["model"], self.env)
                for measure in pivot["measures"]:
                    self.assertIn(measure["fieldName"], self.env[pivot["model"]]._fields)
            for list_def in data["lists"].values():
                self.assertIn(list_def["model"], self.env)
                self.assertTrue(list_def["columns"])
                self.assertTrue(self.env.ref(list_def["actionXmlId"], raise_if_not_found=False))

    def test_reload_is_idempotent_and_keeps_external_ids(self):
        before = {
            name: (self._dashboard(name).id, self._dashboard(name).spreadsheet_data)
            for name in DASHBOARDS
        }
        convert_file(self.env, MODULE, "data/dashboards.xml", {}, "update")
        convert_file(self.env, MODULE, "data/dashboards.xml", {}, "update")
        for name in DASHBOARDS:
            dashboard = self._dashboard(name)
            self.assertEqual(dashboard.id, before[name][0])
            self.assertEqual(dashboard.spreadsheet_data, before[name][1])
        boards = self.env["spreadsheet.dashboard"].search(
            [("id", "in", [before[name][0] for name in DASHBOARDS])]
        )
        self.assertEqual(len(boards), len(DASHBOARDS))

    def test_serialized_payload_and_actions_for_viewer(self):
        viewer = _new_test_user(self.env, "fin_dash_viewer", [FINANCE_GROUPS[0]])
        for xml_name in DASHBOARDS:
            dashboard = self._dashboard(xml_name).with_user(viewer)
            payload = json.loads(dashboard._get_serialized_readonly_dashboard())
            snapshot = payload["snapshot"]
            self.assertEqual(snapshot["sheets"][0]["name"], "Dashboard")
            self.assertIn("settings", snapshot)
            self.assertEqual(payload["translation_namespace"], MODULE)
            action = dashboard.action_open_dashboard()
            self.assertEqual(action["tag"], "action_spreadsheet_dashboard")
            self.assertEqual(action["params"]["dashboard_id"], dashboard.id)
            self.assertEqual(action["name"], DASHBOARDS[xml_name]["name"])

    def test_published_toggle_and_edition_manager(self):
        manager = _new_test_user(
            self.env,
            "fin_dash_editor",
            [FINANCE_GROUPS[0], "spreadsheet_dashboard.group_dashboard_manager"],
        )
        dashboard = self._dashboard("dashboard_vat_cash").with_user(manager)
        # Seeded dashboards are editable (no sample file) and can be unpublished/republished.
        self.assertFalse(dashboard.is_from_data)
        edit_action = dashboard.action_edit_dashboard()
        self.assertEqual(edit_action["tag"], "action_edit_dashboard")
        self.assertEqual(edit_action["params"]["spreadsheet_id"], dashboard.id)
        dashboard.write({"is_published": False})
        self.assertNotIn(dashboard, dashboard.dashboard_group_id.published_dashboard_ids)
        dashboard.write({"is_published": True})
        self.assertIn(dashboard, dashboard.dashboard_group_id.published_dashboard_ids)
        # A manager can save an edited copy of the seeded workbook data.
        copy = dashboard.copy({"name": "VAT and Cash (copy)"})
        self.assertEqual(json.loads(copy.spreadsheet_data)["sheets"][0]["name"], "Dashboard")
        copy.unlink()


@tagged("post_install", "-at_install")
class TestFinanceDashboardHttp(HttpCase):
    def test_dashboard_data_endpoints(self):
        self.authenticate("admin", "admin")
        for name in DASHBOARDS:
            dashboard = self.env.ref(f"{MODULE}.{name}")
            resp = self.url_open(f"/spreadsheet/data/spreadsheet.dashboard/{dashboard.id}")
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertEqual(body["name"], dashboard.name)
            self.assertTrue(body["is_published"])
            snapshot = body["data"]
            self.assertEqual(snapshot["sheets"][0]["name"], "Dashboard")
            legacy = self.url_open(f"/spreadsheet/dashboard/data/{dashboard.id}")
            self.assertEqual(legacy.status_code, 200)
            legacy_body = legacy.json()
            self.assertNotIn("is_sample", legacy_body)
            self.assertEqual(legacy_body["snapshot"]["sheets"][0]["name"], "Dashboard")
            self.assertEqual(legacy_body["translation_namespace"], MODULE)


@tagged("post_install", "-at_install")
class TestFinanceDashboardFormulas(AccountTestInvoicingCommon):
    _test_user_groups = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.document_date = fields.Date.context_today(cls.env.user)
        # Customer invoice 1,200.00 and vendor bill 400.00, both posted, no taxes, today.
        cls.customer_invoice = cls._create_invoice_one_line(
            move_type="out_invoice",
            partner_id=cls.partner_a,
            product_id=cls.product_a,
            price_unit=1200.0,
            tax_ids=[],
            invoice_date=cls.document_date,
            post=True,
        )
        cls.vendor_bill = cls._create_invoice_one_line(
            move_type="in_invoice",
            partner_id=cls.partner_a,
            product_id=cls.product_a,
            price_unit=400.0,
            tax_ids=[],
            invoice_date=cls.document_date,
            post=True,
        )

    def _fiscal_year(self):
        today = fields.Date.to_string(fields.Date.context_today(self.env.user))
        result = self.env["res.company"].get_fiscal_dates([{"company_id": None, "date": today}])
        self.assertTrue(result and result[0], "the company must have a fiscal year")
        return result[0]

    def _period(self, year):
        return self.env["account.account"]._get_date_period_boundaries(
            {"range_type": "year", "year": year}, self.company
        )

    def _debit_credit(self, codes, year):
        return self.env["account.account"].spreadsheet_fetch_debit_credit(
            [
                {
                    "date_range": {"range_type": "year", "year": year},
                    "codes": codes,
                    "company_id": None,
                    "include_unposted": False,
                }
            ]
        )[0]

    def _balance(self, codes, year):
        result = self._debit_credit(codes, year)
        return result["debit"] - result["credit"]

    def _residual(self, codes, date_range):
        return self.env["account.account"].spreadsheet_fetch_residual_amount(
            [
                {
                    "date_range": date_range,
                    "codes": codes,
                    "company_id": None,
                    "include_unposted": False,
                }
            ]
        )[0]["amount_residual"]

    def _expected_balance(self, account_type, year):
        """Posted-line balance of one account type as the ODOO.BALANCE formula builds it."""
        from odoo.fields import Domain

        start, end = self._period(year)
        accounts = self.env["account.account"].search(
            [
                ("account_type", "=", account_type),
                *self.env["account.account"]._check_company_domain(self.company),
            ]
        )
        period_domain = Domain(
            [("account_id.include_initial_balance", "=", True), ("date", "<=", end)]
        ) | Domain(
            [
                ("account_id.include_initial_balance", "=", False),
                ("date", ">=", start),
                ("date", "<=", end),
            ]
        )
        domain = Domain.AND(
            [
                Domain("account_id", "in", accounts.ids),
                period_domain,
                Domain("company_id", "=", self.company.id),
                Domain("move_id.state", "=", "posted"),
            ]
        )
        return self.env["account.move.line"]._read_group(domain, aggregates=["balance:sum"])[0][0]

    def test_account_group_codes_and_fiscal_year(self):
        Account = self.env["account.account"]
        groups = Account.get_account_group(
            ["asset_cash", "asset_receivable", "liability_payable", "income", "expense"]
        )
        for codes in groups:
            self.assertTrue(
                codes, "the test chart must have accounts in each group used by the dashboards"
            )
        fiscal = self._fiscal_year()
        self.assertLessEqual(fiscal["start"], self.document_date)
        self.assertGreaterEqual(fiscal["end"], self.document_date)
        start, end = self._period(fiscal["start"].year)
        self.assertEqual(start, fiscal["start"])
        self.assertEqual(end, fiscal["end"])

    def test_balance_formulas_match_posted_book(self):
        year = self._fiscal_year()["start"].year
        Account = self.env["account.account"]
        cash, receivable, payable, income, expense = Account.get_account_group(
            ["asset_cash", "asset_receivable", "liability_payable", "income", "expense"]
        )
        for account_type, codes in (
            ("asset_cash", cash),
            ("asset_receivable", receivable),
            ("liability_payable", payable),
            ("income", income),
            ("expense", expense),
        ):
            self.assertAlmostEqual(
                self._balance(codes, year),
                self._expected_balance(account_type, year),
                places=2,
                msg=account_type,
            )
        # Customer invoice 1,200 on income/receivable and vendor bill 400 on expense/payable.
        self.assertAlmostEqual(-self._balance(income, year), 1200.0, places=2)
        self.assertAlmostEqual(self._balance(expense, year), 400.0, places=2)
        self.assertAlmostEqual(self._balance(receivable, year), 1200.0, places=2)
        self.assertAlmostEqual(-self._balance(payable, year), 400.0, places=2)
        # Finance Overview "Net result" control: Revenue - Expenses.
        self.assertAlmostEqual(
            -self._balance(income, year) - self._balance(expense, year), 800.0, places=2
        )
        # VAT and Cash DEBIT/CREDIT controls: debit - credit equals the balance.
        cash_result = self._debit_credit(cash, year)
        self.assertEqual(
            cash_result["debit"] - cash_result["credit"], self._balance(cash, year)
        )
        self.assertGreaterEqual(cash_result["debit"], 0.0)
        self.assertGreaterEqual(cash_result["credit"], 0.0)

    def test_residual_formulas_match_open_items(self):
        year = self._fiscal_year()["start"].year
        Account = self.env["account.account"]
        receivable, payable = Account.get_account_group(["asset_receivable", "liability_payable"])
        # No payment: open amounts equal the invoice and the bill.
        self.assertAlmostEqual(
            self._residual(receivable, {"range_type": "year", "year": year}), 1200.0, places=2
        )
        self.assertAlmostEqual(
            self._residual(payable, {"range_type": "year", "year": year}), -400.0, places=2
        )
        # Partial payment on the customer invoice lowers the open receivable.
        payment = self.env["account.payment"].create(
            {
                "amount": 500.0,
                "payment_type": "inbound",
                "partner_type": "customer",
                "partner_id": self.partner_a.id,
                "date": self.document_date,
            }
        )
        payment.action_post()
        (
            self.customer_invoice.line_ids.filtered(
                lambda line: line.account_type == "asset_receivable"
            )
            + payment.move_id.line_ids.filtered(
                lambda line: line.account_type == "asset_receivable"
            )
        ).reconcile()
        self.assertAlmostEqual(
            self._residual(receivable, {"range_type": "year", "year": year}), 700.0, places=2
        )
        # "as of today" residual matches for an invoice dated today.
        today = fields.Date.context_today(self.env.user)
        today_period = {
            "range_type": "day",
            "year": today.year,
            "month": today.month,
            "day": today.day,
        }
        self.assertAlmostEqual(
            self._residual(receivable, today_period),
            700.0,
            places=2,
        )

    def test_partner_balance_formula_available_for_open_items(self):
        """ODOO.PARTNER.BALANCE is available for partner-focused boards; verify its RPC."""
        year = self._fiscal_year()["start"].year
        Account = self.env["account.account"]
        (receivable,) = Account.get_account_group(["asset_receivable"])
        result = self.env["account.account"].spreadsheet_fetch_partner_balance(
            [
                {
                    "partner_ids": [self.partner_a.id],
                    "date_range": {"range_type": "year", "year": year},
                    "codes": receivable,
                    "company_id": None,
                    "include_unposted": False,
                }
            ]
        )[0]
        self.assertAlmostEqual(result["balance"], 1200.0, places=2)


@tagged("post_install", "-at_install")
class TestFinanceDashboardBrowser(HttpCase):
    def test_chrome_editor_and_viewer_render_finance_dashboards(self):
        dashboard = self.env.ref(f"{MODULE}.dashboard_finance_overview")
        js_editor = """
        (async () => {
            const waitFor = (fn, ms = 20000) => new Promise((resolve, reject) => {
                const start = Date.now();
                const tick = () => {
                    const res = fn();
                    if (res) return resolve(res);
                    if (Date.now() - start > ms) return reject(new Error("Timeout"));
                    setTimeout(tick, 150);
                };
                tick();
            });
            await waitFor(() => document.querySelector(".o-spreadsheet .o-grid"), "grid");
            await waitFor(() => document.querySelectorAll(".o-figure").length >= 3, "scorecards");
            const text = document.querySelector(".o_spreadsheet_navbar").textContent;
            if (!text.includes("Finance Overview")) {
                throw new Error("Unexpected dashboard title: " + text);
            }
            console.log("test successful");
        })().catch((e) => {
            console.error("FIN_DASH_EDITOR_FAIL:", e && e.message ? e.message : e);
            throw e;
        });
        """
        self.browser_js(
            f"/odoo/action-action_edit_dashboard?spreadsheet_id={dashboard.id}",
            js_editor,
            login="admin",
            ready="document.readyState === 'complete'",
        )

    def test_chrome_viewer_opens_finance_dashboard(self):
        js_viewer = """
        (async () => {
            const waitFor = (fn, ms = 20000) => new Promise((resolve, reject) => {
                const start = Date.now();
                const tick = () => {
                    const res = fn();
                    if (res) return resolve(res);
                    if (Date.now() - start > ms) return reject(new Error("Timeout"));
                    setTimeout(tick, 150);
                };
                tick();
            });
            await waitFor(
                () => {
                    const sel = ".o_search_panel_section_header";
                    const nodes = Array.from(document.querySelectorAll(sel));
                    return nodes.find((el) => el.textContent.trim() === "Finance");
                },
                "Finance section"
            );
            const item = await waitFor(
                () => document.querySelector(
                    ".o_spreadsheet_dashboard_search_panel li[data-name='Finance Overview']"
                ),
                "Finance Overview entry"
            );
            item.click();
            await waitFor(() => document.querySelector(".o-spreadsheet .o-grid"), "dashboard grid");
            await waitFor(() => document.querySelectorAll(".o-figure").length >= 3, "scorecards");
            const errors = Array.from(document.querySelectorAll(".o_error_dialog"));
            if (errors.length) throw new Error("Error dialog shown: " + errors.length);
            console.log("test successful");
        })().catch((e) => {
            console.error("FIN_DASH_VIEWER_FAIL:", e && e.message ? e.message : e);
            throw e;
        });
        """
        self.browser_js(
            "/odoo/dashboards",
            js_viewer,
            login="admin",
            ready="document.readyState === 'complete'",
        )
