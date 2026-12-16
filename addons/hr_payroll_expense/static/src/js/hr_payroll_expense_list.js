// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { _t as translate } from "@web/core/l10n/translation";
import { patch as patchView } from "@web/core/utils/patch";
import { ListController as PayrollListController } from "@web/views/list/list_controller";

patchView(PayrollListController.prototype, {
    getStaticActionMenuItems() {
        const actionItems = super.getStaticActionMenuItems(...arguments);
        if (this.props.resModel !== "hr.expense") {
            return actionItems;
        }
        actionItems.reportInNextPayslip = {
            isAvailable: () => Boolean(this.model?.root?.selection?.length),
            sequence: 20,
            icon: "receipt_long",
            description: translate("Report in Next Payslip"),
            callback: async () => {
                const selectedIds = await this.model.root.getResIds(true);
                if (!selectedIds.length) {
                    return;
                }
                await this.orm.call(
                    "hr.expense",
                    "action_report_in_next_payslip",
                    [selectedIds]
                );
                await this.model.root.load();
            },
        };
        return actionItems;
    },
});
