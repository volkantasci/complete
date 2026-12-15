// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { patch } from "@web/core/utils/patch";
import { GridController } from "@web_grid/grid_controller";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { ListController } from "@web/views/list/list_controller";
import { TimesheetKpiLeaderboardHeader } from "@sale_timesheet_enterprise/components/timesheet_kpi_header";

patch(ListController, {
    components: {
        ...ListController.components,
        TimesheetKpiLeaderboardHeader,
    },
});

patch(KanbanController, {
    components: {
        ...KanbanController.components,
        TimesheetKpiLeaderboardHeader,
    },
});

patch(GridController, {
    components: {
        ...GridController.components,
        TimesheetKpiLeaderboardHeader,
    },
});
