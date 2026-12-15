// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { patch } from "@web/core/utils/patch";
import {
    CompleteTimesheetGridController,
    CompleteTimesheetToValidateGridController,
} from "@timesheet_grid/views/timesheet_grid_view";
import { TimesheetKpiLeaderboardHeader } from "@sale_timesheet_enterprise/components/timesheet_kpi_header";

patch(CompleteTimesheetGridController, {
    components: {
        ...CompleteTimesheetGridController.components,
        TimesheetKpiLeaderboardHeader,
    },
});

patch(CompleteTimesheetToValidateGridController, {
    components: {
        ...CompleteTimesheetToValidateGridController.components,
        TimesheetKpiLeaderboardHeader,
    },
});
