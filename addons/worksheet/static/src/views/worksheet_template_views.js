// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";

const CASCADE_WARNING = _t(
    "One or more selected templates are already used by existing worksheets. " +
        "Removing a template will also remove the worksheet data tied to it. Continue?"
);

function withUsageWarning(baseProps, records) {
    const inUse = (records || []).some((rec) => Number(rec?.data?.worksheet_count || 0) > 0);
    return inUse ? { ...baseProps, body: CASCADE_WARNING } : baseProps;
}

export class WsTemplateFormController extends FormController {
    setup() {
        super.setup();
        this.propertiesState.editable = true;
    }

    onWillLoadRoot(...args) {
        super.onWillLoadRoot(...args);
        this.propertiesState.editable = true;
    }

    get deleteConfirmationDialogProps() {
        return withUsageWarning(super.deleteConfirmationDialogProps, [this.model.root]);
    }
}

export class WsTemplateListController extends ListController {
    get deleteConfirmationDialogProps() {
        const root = this.model.root;
        const targets = root.isDomainSelected ? root.records : root.selection;
        return withUsageWarning(super.deleteConfirmationDialogProps, targets);
    }
}

export class WsTemplateKanbanController extends KanbanController {
    async deleteRecord(record) {
        const dialogProps = withUsageWarning(
            {
                confirm: async () => {
                    await this.model.root.deleteRecords([record]);
                },
            },
            [record]
        );
        this.deleteRecordsWithConfirmation(dialogProps, [record]);
    }

    get deleteConfirmationDialogProps() {
        const root = this.model.root;
        const targets = root.isDomainSelected ? root.records : root.selection;
        return withUsageWarning(super.deleteConfirmationDialogProps, targets);
    }
}

const views = registry.category("views");
views.add("worksheet_template_form", { ...formView, Controller: WsTemplateFormController });
views.add("worksheet_template_list", { ...listView, Controller: WsTemplateListController });
views.add("worksheet_template_kanban", { ...kanbanView, Controller: WsTemplateKanbanController });
