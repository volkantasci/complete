// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { AccountReportAction } from "@account_reports/components/account_report_action";

patch(AccountReportAction.prototype, {
    get intrastatModeLabel() {
        const options = this.state.options || {};
        const mode = options.intrastat_extended ? "Extended mode" : "Standard mode";
        const partner = options.intrastat_with_vat ? "Partners with VAT numbers" : "All partners";
        return `${mode}, ${partner}`;
    },
    async onToggleIntrastatDirection(key) {
        const selected = new Set(this.state.options.intrastat_type || []);
        if (selected.has(key)) {
            selected.delete(key);
        } else {
            selected.add(key);
        }
        if (!selected.size) {
            selected.add(key);
        }
        this.state.openMenu = null;
        await this.loadReport(this._cloneOptions({ intrastat_type: [...selected] }));
    },
    async onSetIntrastatOption(key, value) {
        this.state.openMenu = null;
        await this.loadReport(this._cloneOptions({ [key]: value }));
    },
});
