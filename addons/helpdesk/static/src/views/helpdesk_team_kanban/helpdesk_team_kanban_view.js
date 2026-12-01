// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { kanbanView } from "@web/views/kanban/kanban_view";

import { HelpdeskDashboard } from "../../components/helpdesk_dashboard/helpdesk_dashboard";

export class HelpdeskTeamKanbanController extends KanbanController {
    static template = "helpdesk.HelpdeskTeamKanbanView";
    static components = {
        ...KanbanController.components,
        HelpdeskDashboard,
    };
}

export const helpdeskTeamKanbanView = {
    ...kanbanView,
    Controller: HelpdeskTeamKanbanController,
};

registry.category("views").add("helpdesk_team_kanban_view", helpdeskTeamKanbanView);
