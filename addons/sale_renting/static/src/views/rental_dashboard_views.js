/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */
import { registry as viewRegistry } from "@web/core/registry";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { KanbanRenderer } from "@web/views/kanban/kanban_renderer";
import { listView } from "@web/views/list/list_view";
import { ListController } from "@web/views/list/list_controller";
import { ListRenderer } from "@web/views/list/list_renderer";
import { RentalDashboard } from "../dashboard/rental_dashboard";

export class RentalDashboardListController extends ListController {
    get actionMenuProps() {
        const baseProps = super.actionMenuProps;
        return {
            ...baseProps,
            onActionExecuted: (info = {}) => {
                baseProps.onActionExecuted(info);
                if (!info.noReload) {
                    this.env.bus.trigger("reload");
                }
            },
        };
    }
}

export class RentalDashboardListRenderer extends ListRenderer {
    static template = "sale_renting.RentalListRenderer";
    static components = {
        ...ListRenderer.components,
        RentalDashboard,
    };
}

export class RentalDashboardKanbanRenderer extends KanbanRenderer {
    static template = "sale_renting.RentalKanbanRenderer";
    static components = {
        ...KanbanRenderer.components,
        RentalDashboard,
    };
}

export const rentalDashboardListView = {
    ...listView,
    Controller: RentalDashboardListController,
    Renderer: RentalDashboardListRenderer,
};

export const rentalDashboardKanbanView = {
    ...kanbanView,
    Renderer: RentalDashboardKanbanRenderer,
};

viewRegistry.category("views").add("rental_dashboard_list", rentalDashboardListView);
viewRegistry.category("views").add("rental_dashboard_kanban", rentalDashboardKanbanView);
