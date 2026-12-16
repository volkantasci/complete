// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { ListController } from "@web/views/list/list_controller";

patch(ListController.prototype, {
    getStaticActionMenuItems() {
        const items = super.getStaticActionMenuItems(...arguments);
        if (this.props.resModel !== "hr.expense") {
            return items;
        }
        items.reportInNextPayslip = {
            isAvailable: () => Boolean(this.model?.root?.selection?.length),
            sequence: 20,
            icon: "receipt_long",
            description: _t("Report in Next Payslip"),
            callback: async () => {
                const resIds = await this.model.root.getResIds(true);
                if (!resIds.length) {
                    return;
                }
                await this.orm.call(
                    "hr.expense",
                    "action_report_in_next_payslip",
                    [resIds]
                );
                await this.model.root.load();
            },
        };
        return items;
    },
});
