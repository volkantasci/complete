/* License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */

import {registry} from "@web/core/registry";

function openFromDashboard() {
    return [
        {
            content: "Open the bank journal from the dashboard",
            trigger: ".o_kanban_record:contains(Reconcile Reopen Bank) a[name='open_action']",
            run: "click",
        },
        {
            content: "The right pane shows the selected line's form",
            trigger: ".o_account_reconcile_oca_info .o_form_view",
        },
    ];
}

registry.category("web_tour.tours").add("account_reconcile_oca_reopen", {
    steps: () => [
        ...openFromDashboard(),
        {
            content: "Back to the dashboard",
            trigger: ".o_back_button",
            run: "click",
        },
        {
            trigger: ".o_kanban_record:contains(Reconcile Reopen Bank)",
        },
        ...openFromDashboard(),
        {
            content: "Reload the page",
            trigger: ".o_account_reconcile_oca_info .o_form_view",
            run() {
                window.location.reload();
            },
            expectUnloadPage: true,
        },
        {
            content: "After a reload, the right pane shows the selected line's form",
            trigger: ".o_account_reconcile_oca_info .o_form_view",
        },
    ],
});
