// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { proxy, useEffect } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";

export class AccrualListController extends ListController {
    static template = "account_reports.AccrualListView";

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.accrual = proxy({ hasActive: false, info: false });
        useEffect(
            () => {
                if (this.model.isReady()) {
                    this.loadAccrualInfo();
                }
            },
            () => [this.model.isReady(), (this.model.root?.records || []).length]
        );
    }

    get accrualDate() {
        return this.props.context?.accrual_date || this.props.context?.date || false;
    }

    async loadAccrualInfo() {
        const info = await this.orm.call("account.report", "get_accrual_list_info", [], {
            date: this.accrualDate || false,
        });
        this.accrual.info = info || false;
        this.accrual.hasActive = Boolean(info && info.active_count);
    }

    async onSeeActiveAccrualEntries() {
        const act =
            this.accrual.info?.active_entries_action ||
            (await this.orm.call("account.report", "get_active_accrual_entries_action", [], {
                date: this.accrualDate || false,
            }));
        if (act) {
            await this.actionService.doAction(act);
        }
    }
}

export const accrualListView = {
    ...listView,
    Controller: AccrualListController,
};

registry.category("views").add("account_reports.AccrualListView", accrualListView);
