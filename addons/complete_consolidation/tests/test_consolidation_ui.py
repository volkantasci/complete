# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo.tests import HttpCase, tagged

WAIT_JS = """
const waitFor = (fn, label, ms = 20000) =>
    new Promise((resolve, reject) => {
        const start = Date.now();
        const tick = () => {
            const res = fn();
            if (res) return resolve(res);
            if (Date.now() - start > ms) {
                return reject(new Error("Timeout waiting for " + label));
            }
            setTimeout(tick, 120);
        };
        tick();
    });
const assertNoFa = () => {
    const fa = document.querySelectorAll(".o_cr_root i.fa, .o_cr_root span.fa");
    if (fa.length > 0) {
        throw new Error("Forbidden .fa icon inside report: " + fa[0].outerHTML);
    }
};
"""


@tagged("post_install", "-at_install")
class TestConsolidationUI(HttpCase):
    """Headless Chrome UI tests for Multi-Company Consolidated Statements (A5, A6)."""

    def _seed_companies(self):
        eur = self.env.ref("base.EUR")
        usd = self.env.ref("base.USD")
        eur.active = True
        usd.active = True
        parent = self.env["res.company"].create(
            {
                "name": "UI EuroHoldings BV",
                "currency_id": eur.id,
                "country_id": self.env.ref("base.be").id,
            }
        )
        sub = self.env["res.company"].create(
            {
                "name": "UI Atlantic Inc",
                "currency_id": usd.id,
                "country_id": self.env.ref("base.us").id,
            }
        )
        admin = self.env.ref("base.user_admin").sudo()
        admin.write(
            {
                "company_ids": [(4, parent.id), (4, sub.id)],
                "company_id": parent.id,
                "group_ids": [(4, self.env.ref("base.group_multi_company").id)],
            }
        )
        self.env["account.chart.template"].try_loading(
            "generic_coa", company=parent, install_demo=False
        )
        self.env["account.chart.template"].try_loading(
            "generic_coa", company=sub, install_demo=False
        )
        parent.sudo().write({"currency_id": eur.id})
        sub.sudo().write({"currency_id": usd.id})
        self.env["res.currency.rate"].sudo().search(
            [("currency_id", "=", usd.id), ("company_id", "=", parent.id)]
        ).unlink()
        self.env["res.currency.rate"].sudo().create(
            [
                {
                    "name": date(2026, 1, 1),
                    "currency_id": usd.id,
                    "company_id": parent.id,
                    "rate": 1.05,
                },
                {
                    "name": date(2026, 12, 1),
                    "currency_id": usd.id,
                    "company_id": parent.id,
                    "rate": 1.25,
                },
            ]
        )
        p_j = (
            self.env["account.journal"]
            .with_company(parent)
            .create(
                {"name": "UI P Ops", "type": "general", "code": "UIPO", "company_id": parent.id}
            )
        )
        s_j = (
            self.env["account.journal"]
            .with_company(sub)
            .create({"name": "UI S Ops", "type": "general", "code": "UISO", "company_id": sub.id})
        )
        p_cash = (
            self.env["account.account"]
            .with_company(parent)
            .search(
                [("company_ids", "in", parent.id), ("account_type", "=", "asset_cash")], limit=1
            )
        )
        p_eq = (
            self.env["account.account"]
            .with_company(parent)
            .search([("company_ids", "in", parent.id), ("account_type", "=", "equity")], limit=1)
        )
        s_cash = (
            self.env["account.account"]
            .with_company(sub)
            .search([("company_ids", "in", sub.id), ("account_type", "=", "asset_cash")], limit=1)
        )
        s_eq = (
            self.env["account.account"]
            .with_company(sub)
            .search([("company_ids", "in", sub.id), ("account_type", "=", "equity")], limit=1)
        )
        for co, jnl, cash, eq, amt in (
            (parent, p_j, p_cash, p_eq, 100000.0),
            (sub, s_j, s_cash, s_eq, 105000.0),
        ):
            mv = (
                self.env["account.move"]
                .with_company(co)
                .create(
                    {
                        "journal_id": jnl.id,
                        "date": date(2026, 1, 15),
                        "company_id": co.id,
                        "line_ids": [
                            (
                                0,
                                0,
                                {"account_id": cash.id, "debit": amt, "credit": 0.0, "name": "Cap"},
                            ),
                            (
                                0,
                                0,
                                {"account_id": eq.id, "debit": 0.0, "credit": amt, "name": "Cap"},
                            ),
                        ],
                    }
                )
            )
            mv.action_post()
        return parent, sub

    def test_01_balance_sheet_horizontal_groups_options_and_audit(self):
        """Scenario A5: Balance Sheet consolidation, By Company, Options, CTA, drill-down."""
        parent, sub = self._seed_companies()
        cids_param = f"{parent.id}-{sub.id}"
        check_js = (
            WAIT_JS
            + """
(async () => {
    await waitFor(() => document.querySelector(".o_cr_root .o_cr_table tbody tr"), "BS table");
    assertNoFa();
    // Open Options dropdown and assert Consolidation is auto-checked
    document.querySelector(".o_cr_options_pill").click();
    const consBtn = await waitFor(
        () => document.querySelector(".o_cr_opt_consolidation"),
        "Consolidation opt"
    );
    if (!consBtn.textContent.includes("✓")) {
        throw new Error("Expected Consolidation option auto-checked in multi-company mode");
    }
    // Toggle Hide lines at 0
    document.querySelector(".o_cr_opt_hide_zero").click();
    await new Promise((r) => setTimeout(r, 400));
    // Switch Horizontal Group to By Company
    document.querySelector(".o_cr_hg_pill").click();
    const byCoBtn = await waitFor(
        () => [...document.querySelectorAll(".o_cr_menu_item")].find(
            (b) => b.textContent.includes("By Company")
        ),
        "By Company menu item"
    );
    byCoBtn.click();
    await waitFor(
        () => document.querySelector(".o_cr_colgroup_hdr") &&
              document.querySelector(".o_cr_table").textContent.includes("UI Atlantic Inc") &&
              document.querySelector(".o_cr_table").textContent.includes("Total"),
        "By Company columns"
    );
    // Verify CTA notice banner renders
    const warn = document.querySelector(".o_cr_warning_banner");
    if (!warn || !warn.textContent.includes("CTA")) {
        throw new Error("Expected multi-currency CTA notice banner");
    }
    // Verify audit drill-down opens consolidated journal items with Rate column
    const auditBtn = await waitFor(() => document.querySelector(".o_cr_audit_btn"), "Audit btn");
    auditBtn.click();
    await waitFor(
        () => document.querySelector(".o_list_view") &&
              document.querySelector(".o_list_view").textContent.includes("Rate"),
        "Consolidated audit list view"
    );
    console.log("test successful");
})();
"""
        )
        self.browser_js(
            "/odoo/consolidation-balance-sheet",
            check_js,
            login="admin",
            cookies={"cids": cids_param},
            success_signal="test successful",
        )
