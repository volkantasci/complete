// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { onWillStart } from "@odoo/owl";
import { RottingKanbanRenderer } from "@mail/js/rotting_mixin/rotting_kanban_renderer";
import { rottingKanbanView } from "@mail/js/rotting_mixin/rotting_kanban_view";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";

export class HelpdeskTicketKanbanRenderer extends RottingKanbanRenderer {
    setup() {
        super.setup();
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.isHelpdeskManager = false;
        onWillStart(async () => {
            this.isHelpdeskManager = await user.hasGroup("helpdesk.group_helpdesk_manager");
        });
    }

    canCreateGroup() {
        const ctx = (this.props.list && this.props.list.context) || {};
        if (this.props.list && this.props.list.groupByField?.name === "stage_id") {
            return Boolean(super.canCreateGroup() && this.isHelpdeskManager && ctx.default_team_id);
        }
        return super.canCreateGroup();
    }

    get canResequenceGroups() {
        if (this.props.list && this.props.list.groupByField?.name === "stage_id") {
            return Boolean(super.canResequenceGroups && this.isHelpdeskManager);
        }
        return super.canResequenceGroups;
    }

    async deleteGroup(group) {
        if (
            this.props.list &&
            this.props.list.groupByField?.name === "stage_id" &&
            group &&
            group.value
        ) {
            const action = await this.orm.call("helpdesk.stage", "action_unlink_wizard", [
                [group.value],
            ]);
            if (action) {
                await this.actionService.doAction(action, {
                    onClose: async () => {
                        await this.props.list.model.load();
                    },
                });
                return;
            }
        }
        return super.deleteGroup(group);
    }
}

export const helpdeskTicketKanbanView = {
    ...rottingKanbanView,
    Renderer: HelpdeskTicketKanbanRenderer,
};

registry.category("views").add("helpdesk_ticket_kanban", helpdeskTicketKanbanView);
