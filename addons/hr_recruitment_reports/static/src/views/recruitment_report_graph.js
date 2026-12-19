// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { GraphRenderer } from "@web/views/graph/graph_renderer";
import { graphView } from "@web/views/graph/graph_view";

export class RecruitmentGraphRenderer
    extends GraphRenderer {
    getScaleOptions() {
        const scaleOptions = super.getScaleOptions();
        if (scaleOptions.yAxes) {
            scaleOptions.yAxes["suggestedMax"] = 7;
        }
        return scaleOptions;
    }
}

export const recruitmentReportGraphView = {
    ...graphView,
    "Renderer": RecruitmentGraphRenderer,
};

registry
    .category("views")
    .add("recruitment_report_view_graph", recruitmentReportGraphView);
