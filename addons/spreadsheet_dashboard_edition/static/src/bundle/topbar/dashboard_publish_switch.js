// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import * as oSpreadsheet from "@odoo/o-spreadsheet";
import { Component } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

const topbarWidgets = oSpreadsheet.registries.topbarComponentRegistry;

export class DashboardPublishToggle extends Component {
    static template = "spreadsheet_dashboard_edition.DashboardPublishSwitch";

    get editorHost() {
        const customCfg = this.env.model.config.custom;
        return customCfg ? customCfg.spreadsheetAction : null;
    }

    get publishedFlag() {
        const host = this.editorHost;
        return Boolean(host && host.state.isPublished);
    }

    get lockedMode() {
        return Boolean(this.env.model.getters.isReadonly());
    }

    get statusCaption() {
        return this.publishedFlag ? _t("Published") : _t("Unpublished");
    }

    async handleSwitchClick() {
        const host = this.editorHost;
        if (this.lockedMode || !host || !host.togglePublished) {
            return;
        }
        await host.togglePublished();
    }
}

topbarWidgets.add("dashboard_publish", {
    component: DashboardPublishToggle,
    sequence: 15,
    isVisible(env) {
        const customCfg = env.model.config.custom;
        const host = customCfg ? customCfg.spreadsheetAction : null;
        return Boolean(host && host.resModel === "spreadsheet.dashboard" && !env.isSmall);
    },
});
