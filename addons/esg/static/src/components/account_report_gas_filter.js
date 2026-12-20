// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { AccountReportAction } from "@account_reports/components/account_report_action";

patch(AccountReportAction.prototype, {
    async onToggleCarbonGas(code) {
        const selected = new Set(this.state.options.carbon_report_selected_gas || []);
        if (selected.has(code)) {
            selected.delete(code);
        } else {
            selected.add(code);
        }
        this.state.openMenu = null;
        await this.loadReport(
            this._cloneOptions({ carbon_report_selected_gas: [...selected] })
        );
    },
});
