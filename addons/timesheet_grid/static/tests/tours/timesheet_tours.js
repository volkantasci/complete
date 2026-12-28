// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";

const tours = registry.category("web_tour.tours");

/**
 * R18.2: the grid input step targets the grid cell input (opened from the today
 * cell), enters a duration of ten and advances with the automatic step. The systray
 * step recognizes the timer icon by its play-circle data value.
 */
tours.add("timesheet_grid_input_ten", {
    steps: () => [
        {
            trigger: ".o_grid_view .o_grid_row_header",
            content: "Pick a row of the timesheet grid.",
            run: "click",
        },
        {
            trigger: ".o_grid_view .o_grid_cell.o_grid_today, .o_grid_view .o_grid_cell",
            content: "Open today's grid cell for editing.",
            run: "click",
        },
        {
            trigger: ".o_grid_view .o_grid_cell_input",
            content: "Enter ten as the recorded duration.",
            run: "edit 10",
        },
        {
            isActive: ["auto"],
            trigger: ".o_grid_view .o_grid_cell_input",
            content: "Advance from the duration input.",
            async run({ press }) {
                await press("Enter");
            },
        },
        {
            trigger: ".o_grid_view .o_grid_cell:contains(10h)",
            content: "The duration of ten hours is recorded in the grid.",
        },
    ],
});

tours.add("timesheet_systray_play_circle", {
    steps: () => [
        {
            trigger: ".o_ts_systray_btn [data-icon='play_circle']",
            content: "Find the timer icon by its play-circle data value.",
            run: "click",
        },
        {
            trigger: ".o_ts_systray_popover",
            content: "The timer popover opens.",
        },
    ],
});
