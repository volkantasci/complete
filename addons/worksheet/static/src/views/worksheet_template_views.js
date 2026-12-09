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

function patchWarningBody(props, records) {
    const referenced = (records || []).some((item) => Number(item?.data?.worksheet_count || 0) > 0);
    return referenced ? { ...props, body: CASCADE_WARNING } : props;
}

function selectedRootRecords(root) {
    return root.isDomainSelected ? root.records : root.selection;
}

function makeGuardedController(Base, pickRecords) {
    return class extends Base {
        get deleteConfirmationDialogProps() {
            return patchWarningBody(super.deleteConfirmationDialogProps, pickRecords(this));
        }
    };
}

export class WsTemplateFormController extends makeGuardedController(FormController, (ctrl) => [
    ctrl.model.root,
]) {
    setup() {
        super.setup();
        this.propertiesState.editable = true;
    }

    onWillLoadRoot(...rest) {
        super.onWillLoadRoot(...rest);
        this.propertiesState.editable = true;
    }
}

export class WsTemplateListController extends makeGuardedController(ListController, (ctrl) =>
    selectedRootRecords(ctrl.model.root)
) {}

export class WsTemplateKanbanController extends makeGuardedController(KanbanController, (ctrl) =>
    selectedRootRecords(ctrl.model.root)
) {
    async deleteRecord(record) {
        const confirm = async () => this.model.root.deleteRecords([record]);
        this.deleteRecordsWithConfirmation(patchWarningBody({ confirm }, [record]), [record]);
    }
}

for (const [key, baseView, Controller] of [
    ["worksheet_template_form", formView, WsTemplateFormController],
    ["worksheet_template_list", listView, WsTemplateListController],
    ["worksheet_template_kanban", kanbanView, WsTemplateKanbanController],
]) {
    registry.category("views").add(key, { ...baseView, Controller });
}
