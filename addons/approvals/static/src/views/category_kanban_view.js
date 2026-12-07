// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { kanbanView } from "@web/views/kanban/kanban_view";

export class CompleteCategoryKanbanController extends KanbanController {
    setup() {
        super.setup();
        this.actionService = useService("action");
    }

    async onClickNewRequest() {
        await this.actionService.doAction({
            type: "ir.actions.act_window",
            name: _t("New Request"),
            res_model: "approval.request",
            view_mode: "form",
            views: [[false, "form"]],
            target: "current",
        });
    }
}

export const completeApprovalsCategoryKanbanView = {
    ...kanbanView,
    Controller: CompleteCategoryKanbanController,
    buttonTemplate: "approvals.CategoryKanbanButtons",
};

registry.category("views").add("approvals_category_kanban", completeApprovalsCategoryKanbanView);
