/* License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html). */

import {download} from "@web/core/network/download";
import {registry} from "@web/core/registry";

// The general ledger's HTML page in the backend: its Export button and the
// links it adds to accounts and amounts. Run by test_general_ledger_html_tour.

// The clicks in the report and on the breadcrumb are native clicks: the tour
// helper's click stalls headless Chrome once the report's iframe has been
// loaded again (seen on Community 20.0.post20261106).

let exportDownload = null;
let clickedResId = null;

function fail(message) {
    throw new Error(message);
}

function backToReport() {
    return [
        {
            content: "Go back to the report",
            trigger: ".o_back_button",
            run() {
                this.anchor.click();
            },
        },
        {
            content: "The report links are added again",
            trigger: ":iframe .page a[href='#'] > span[domain]",
        },
    ];
}

registry.category("web_tour.tours").add("account_financial_report_general_ledger_html", {
    steps: () => [
        {
            content: "Receivable accounts only",
            trigger: ".modal div[name='receivable_accounts_only'] input",
            run: "click",
        },
        {
            trigger: ".modal div[name='account_ids'] .o_tag",
        },
        {
            content: "View the report (button_export_html)",
            trigger: ".modal button[name='button_export_html']",
            run: "click",
        },
        {
            content: "The report links are added in the HTML page",
            trigger: ":iframe .page a[href='#'] > span[domain]",
        },
        // Export: the button asks /report/download for the XLSX version and
        // the browser receives a file (status 200, not an HTML error page).
        {
            content: "Click Export",
            trigger: ".o_control_panel button:contains(Export)",
            async run(helpers) {
                const originalDownload = download._download;
                download._download = (options) => {
                    download._download = originalDownload;
                    exportDownload = {
                        options,
                        result: originalDownload(options),
                    };
                    return exportDownload.result;
                };
                await helpers.click();
            },
        },
        {
            content: "Export downloaded an XLSX file",
            trigger: ".o_control_panel button:contains(Export)",
            async run() {
                if (!exportDownload) {
                    fail("Export did not ask for a download");
                }
                const [url, reportType] = JSON.parse(exportDownload.options.data.data);
                if (reportType !== "xlsx") {
                    fail(`Export asked for ${reportType}, not xlsx`);
                }
                if (!url.startsWith("/report/xlsx/a_f_r.report_general_ledger_xlsx?")) {
                    fail(`Export asked for ${url}`);
                }
                const filename = await exportDownload.result;
                if (!filename || !filename.endsWith(".xlsx")) {
                    fail(`Export received ${filename}, not an .xlsx file`);
                }
            },
        },
        // An amount with a domain (the partner's initial balance) opens the
        // journal items it sums up: the one invoice of the previous year.
        {
            content: "Click the initial balance debit",
            trigger: ":iframe a[href='#'] > span[res-model='account.move.line'][domain]",
            run() {
                this.anchor.click();
            },
        },
        {
            content: "The journal items of that amount open in a list",
            trigger: ".o_list_view .o_data_row",
            run() {
                const rows = document.querySelectorAll(".o_list_view .o_data_row");
                if (rows.length !== 1) {
                    fail(`Expected 1 journal item, got ${rows.length}`);
                }
                if (!document.querySelector(".o_last_breadcrumb_item").textContent.includes("Account Move Line")) {
                    fail("The list is not the journal items list");
                }
            },
        },
        ...backToReport(),
        // An amount of a line opens that journal item.
        {
            content: "Click the debit of a line",
            trigger: ":iframe .lines .amount a[href='#'] > span[res-model='account.move.line'][res-id]",
            run() {
                clickedResId = this.anchor.getAttribute("res-id");
                this.anchor.click();
            },
        },
        {
            content: "The journal item opens",
            trigger: ".o_form_view",
            run() {
                if (!window.location.pathname.endsWith(`/account.move.line/${clickedResId}`)) {
                    fail(`Expected journal item ${clickedResId}, got ${window.location.pathname}`);
                }
            },
        },
        ...backToReport(),
        // The account code of a line opens the account (upstream links it to
        // the account's form view through res-id/res-model/view-type).
        {
            content: "Click an account",
            trigger: ":iframe a[href='#'] > span[res-model='account.account']",
            run() {
                clickedResId = this.anchor.getAttribute("res-id");
                this.anchor.click();
            },
        },
        {
            content: "The account opens",
            trigger: ".o_form_view",
            run() {
                if (!window.location.pathname.endsWith(`/account.account/${clickedResId}`)) {
                    fail(`Expected account ${clickedResId}, got ${window.location.pathname}`);
                }
            },
        },
    ],
});
