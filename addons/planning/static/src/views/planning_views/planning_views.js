// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { formView } from "@web/views/form/form_view";
import { FormController } from "@web/views/form/form_controller";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { listView } from "@web/views/list/list_view";
import { ListController } from "@web/views/list/list_controller";
import { askRecurrenceScope } from "../../dialogs/recurrence_scope_dialog";

const ARCHIVE_RESOURCE_WARNING = _t(
    "Archiving this resource will keep past shifts intact, split ongoing shifts, and convert future shifts into Open Shifts. Do you want to continue?"
);

export class CompleteShiftFormController extends FormController {
    async deleteRecord() {
        const root = this.model.root;
        if (root.data?.recurrency_id) {
            const scope = await askRecurrenceScope(this.dialogService, {
                title: _t("Delete Recurrent Shift"),
                body: _t("Choose which recurring shifts you want to delete."),
                confirmLabel: _t("Delete"),
                confirmClass: "btn-danger",
            });
            if (!scope) {
                return;
            }
            await this.orm.call(root.resModel, "action_unlink", [[root.resId], scope], {
                context: root.context,
            });
            this.skipSaveOnLeave = true;
            if (this.env.inDialog) {
                await this.env.dialogData?.close?.();
            } else {
                this.env.config.historyBack();
            }
            return;
        }
        return super.deleteRecord();
    }
}

export class PlanningListController extends ListController {
    async onDeleteSelectedRecords() {
        const selected = this.model.root.selection || [];
        const hasRecurrent = selected.some((rec) => Boolean(rec.data?.recurrency_id));
        if (hasRecurrent && selected.length) {
            const scope = await askRecurrenceScope(this.dialogService, {
                title: _t("Delete Recurrent Shift"),
                body: _t("Some selected shifts belong to recurring series. Choose which shifts to delete."),
                confirmLabel: _t("Delete"),
                confirmClass: "btn-danger",
            });
            if (!scope) {
                return;
            }
            const resIds = selected.map((r) => r.resId);
            await this.orm.call(this.model.root.resModel, "action_unlink", [resIds, scope], {
                context: this.model.root.context,
            });
            await this.model.load();
            return;
        }
        return super.onDeleteSelectedRecords();
    }
}

export class CompleteShiftKanbanController extends KanbanController {
    async deleteRecord(record) {
        if (record?.data?.recurrency_id) {
            const scope = await askRecurrenceScope(this.dialog, {
                title: _t("Delete Recurrent Shift"),
                body: _t("Choose which recurring shifts you want to delete."),
                confirmLabel: _t("Delete"),
                confirmClass: "btn-danger",
            });
            if (!scope) {
                return;
            }
            await this.model.orm.call(record.resModel, "action_unlink", [[record.resId], scope], {
                context: record.context,
            });
            await this.model.load();
            return;
        }
        return super.deleteRecord(record);
    }
}

export class ResourceArchiveFormController extends FormController {
    get archiveDialogProps() {
        return {
            ...super.archiveDialogProps,
            body: ARCHIVE_RESOURCE_WARNING,
        };
    }
}

export class ResourceArchiveListController extends ListController {
    get archiveDialogProps() {
        return {
            ...super.archiveDialogProps,
            body: ARCHIVE_RESOURCE_WARNING,
        };
    }
}

const viewRegistry = registry.category("views");
const planningViewOverrides = [
    ["planning_form", formView, CompleteShiftFormController],
    ["planning_tree", listView, PlanningListController],
    ["planning_kanban", kanbanView, CompleteShiftKanbanController],
    ["resource_form_view", formView, ResourceArchiveFormController],
    ["resource_list_view", listView, ResourceArchiveListController],
];
for (const [viewKey, baseView, CustomController] of planningViewOverrides) {
    viewRegistry.add(viewKey, { ...baseView, Controller: CustomController });
}
