// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { onMounted, onPatched, useSubEnv } from "@odoo/owl";
import { DataCleaningCommonListController } from "@data_recycle/views/data_cleaning_common_list";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { listView } from "@web/views/list/list_view";
import { ListRenderer } from "@web/views/list/list_renderer";

const MERGE_CONFIRM_TEXT = _t(
    "Merging duplicate records permanently transfers related links into the selected master record " +
        "and cannot be reversed. Are you sure you want to proceed?"
);

export class DmListRenderer extends ListRenderer {
    static groupRowTemplate = "data_cleaning.DmListRenderer.GroupRow";
    static components = {
        ...ListRenderer.components,
        Dropdown,
        DropdownItem,
    };

    setup() {
        super.setup();
        this.actionService = useService("action");
    }

    hasEditRuleAction(group) {
        return Boolean(
            group.groupByField?.name === "group_id" &&
                group.record?.resId &&
                group.record?.data?.model_id?.id
        );
    }

    async openEditRuleModal(group) {
        const ruleId = group.record?.data?.model_id?.id;
        if (!ruleId) {
            return;
        }
        await this.actionService.doAction(
            {
                type: "ir.actions.act_window",
                name: _t("Deduplication Rule"),
                res_model: "data_merge.model",
                res_id: ruleId,
                views: [[false, "form"]],
                target: "new",
            },
            {
                onClose: async () => {
                    await this.props.list.model.load();
                },
            }
        );
    }

    toggleMasterHighlight(group, highlighted) {
        const table = this.tableRef?.() || document;
        const selector = `tr.o_data_row[data-group-id="${CSS.escape(group.id)}"]`;
        for (const row of table.querySelectorAll(selector)) {
            const toggle = row.querySelector('[name="is_master"] input[type="checkbox"]');
            row.classList.toggle("o_dm_master_highlight", Boolean(highlighted && toggle?.checked));
        }
    }

    onMergeGroupClick(group) {
        this.toggleMasterHighlight(group, false);
        if (this.env.dmRequestGroupMerge) {
            this.env.dmRequestGroupMerge(group);
        }
    }
}

class DmListModel extends listView.Model {
    async load(params = {}) {
        const activeGroupBy = params.groupBy !== undefined ? params.groupBy : this.root?.groupBy;
        const nextParams =
            activeGroupBy && activeGroupBy.length ? params : { ...params, groupBy: ["group_id"] };
        return super.load(nextParams);
    }
}

export class DmListController extends DataCleaningCommonListController {
    setup() {
        super.setup();
        this.dialogService = useService("dialog");
        useSubEnv({ dmRequestGroupMerge: (group) => this.confirmGroupMerge(group) });

        const syncHeaderButtons = () => {
            const container = this.rootRef();
            if (!container) {
                return;
            }
            const chosen = this.model.root.selection || [];
            const allActive = chosen.length > 0 && chosen.every((rec) => rec.data.active === true);
            const allArchived = chosen.length > 0 && chosen.every((rec) => rec.data.active === false);
            const toggle = (name, show) => {
                const btn = container.querySelector(`.o_control_panel button[name="${name}"]`);
                if (btn) {
                    btn.classList.toggle("d-none", !show);
                }
            };
            toggle("action_validate_merge", allActive);
            toggle("action_discard_selected_records", allActive);
            toggle("action_undiscard_selected_records", allArchived);
        };
        onMounted(syncHeaderButtons);
        onPatched(syncHeaderButtons);
    }

    get modelParams() {
        const params = super.modelParams;
        params.config = {
            ...params.config,
            openGroupsByDefault: true,
        };
        const prevSaved = params.hooks?.onRecordSaved;
        params.hooks = {
            ...params.hooks,
            onRecordSaved: async (record, changes) => {
                if (prevSaved) {
                    await prevSaved(record, changes);
                }
                if (changes && "is_master" in changes) {
                    await this.model.load();
                }
            },
        };
        return params;
    }

    openRecord(record) {
        if (!record?.data?.res_id?.resId || record.data.is_deleted) {
            return;
        }
        super.openRecord(record);
    }

    async _finishMerge(outcome) {
        const mergedCount = Number(outcome?.records_merged || 0);
        this.notificationService.add(
            mergedCount === 1
                ? _t("1 duplicate record was merged.")
                : _t("%s duplicate records were merged.", mergedCount),
            { type: "success" }
        );
        if (outcome?.back_to_model) {
            this.env.config.historyBack();
        } else {
            await this.discardSelection();
            await this.model.load();
        }
    }

    confirmGroupMerge(group) {
        const groupResId = group?.record?.resId;
        if (!groupResId) {
            return;
        }
        this.dialogService.add(ConfirmationDialog, {
            title: _t("Merge Records"),
            body: MERGE_CONFIRM_TEXT,
            confirmLabel: _t("Merge"),
            cancelLabel: _t("Discard"),
            confirm: async () => {
                const outcome = await this.orm.call("data_merge.group", "merge_records", [[groupResId]]);
                await this._finishMerge(outcome);
            },
            cancel: () => {},
        });
    }

    confirmBulkMerge() {
        const chosen = this.model.root.selection || [];
        if (!chosen.length) {
            return;
        }
        const byGroup = {};
        for (const rec of chosen) {
            const gid = rec.data.group_id?.id;
            if (!gid) {
                continue;
            }
            if (!byGroup[gid]) {
                byGroup[gid] = [];
            }
            byGroup[gid].push(rec.resId);
        }
        this.dialogService.add(ConfirmationDialog, {
            title: _t("Merge Selected Duplicates"),
            body: MERGE_CONFIRM_TEXT,
            confirmLabel: _t("Merge all"),
            cancelLabel: _t("Discard"),
            confirm: async () => {
                const outcome = await this.orm.call("data_merge.group", "merge_multiple_records", [byGroup]);
                await this._finishMerge(outcome);
            },
            cancel: () => {},
        });
    }

    async beforeExecuteActionButton(clickParams) {
        if (clickParams.name === "action_validate_merge") {
            this.confirmBulkMerge();
            return false;
        }
        return super.beforeExecuteActionButton(clickParams);
    }
}

registry.category("views").add("data_merge_list", {
    ...listView,
    Model: DmListModel,
    Controller: DmListController,
    Renderer: DmListRenderer,
});
