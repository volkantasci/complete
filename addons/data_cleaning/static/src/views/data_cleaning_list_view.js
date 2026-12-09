// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { onMounted, onPatched } from "@odoo/owl";
import { DataCleaningCommonListController } from "@data_recycle/views/data_cleaning_common_list";
import { registry } from "@web/core/registry";
import { listView } from "@web/views/list/list_view";

export class DcListController extends DataCleaningCommonListController {
    setup() {
        super.setup();
        const syncBulkButtons = () => {
            const container = this.rootRef();
            if (!container) {
                return;
            }
            const chosen = this.model.root.selection || [];
            const onlyActive = chosen.length > 0 && chosen.every((rec) => rec.data.active === true);
            const onlyArchived = chosen.length > 0 && chosen.every((rec) => rec.data.active === false);
            const setVisible = (actionName, visible) => {
                const el = container.querySelector(`.o_control_panel button[name="${actionName}"]`);
                if (el) {
                    el.classList.toggle("d-none", !visible);
                }
            };
            setVisible("action_validate", onlyActive);
            setVisible("action_discard", onlyActive);
            setVisible("action_undiscard", onlyArchived);
        };
        onMounted(syncBulkButtons);
        onPatched(syncBulkButtons);
    }

    openRecord(record) {
        if (!record?.data?.res_id?.resId) {
            return;
        }
        super.openRecord(record);
    }
}

registry.category("views").add("data_cleaning_list", {
    ...listView,
    Controller: DcListController,
});
