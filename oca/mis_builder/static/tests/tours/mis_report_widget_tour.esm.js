/* Copyright 2026 Complete contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html). */

import {registry} from "@web/core/registry";

// The preview of a report instance (the mis_report_widget field widget): the
// KPI table, the action icons, the wide display toggle, and an annotation
// added through the cell menu and the annotation dialog, as a user does it.
registry.category("web_tour.tours").add("mis_builder_widget_preview", {
    steps: () => [
        {
            content: "The KPI cell shows the value of its expression",
            trigger: ".oe_mis_builder_content tbody td.mis_builder_amount:contains(42)",
        },
        ...["refresh", "print", "download", "fullscreen"].map((icon) => ({
            content: `The ${icon} icon is shown`,
            trigger: `.oe_mis_builder_content .oi[data-icon='${icon}']`,
        })),
        {
            content: "Switch to the wide display",
            trigger: ".oe_mis_builder_content button:has(#icon_resize)",
            run: "click",
        },
        {
            content: "The resize icon follows the wide display",
            trigger: "#icon_resize[data-icon='fullscreen_exit']",
        },
        {
            content: "Open the menu of the KPI cell",
            trigger: ".oe_mis_builder_content td.mis_builder_amount .dropdown-toggle",
            run: "click",
        },
        {
            content: "Choose Annotate",
            trigger: ".oe_mis_builder_content a.js_tag",
            run: "click",
        },
        {
            content: "Write the note",
            trigger: ".modal textarea",
            run: "edit widget note",
        },
        {
            content: "Confirm the note",
            trigger: ".modal button:contains(Confirm)",
            run: "click",
        },
        {
            content: "The note is shown under the table",
            trigger: ".oe_mis_builder_footnote_table tr:contains(widget note)",
        },
    ],
});
