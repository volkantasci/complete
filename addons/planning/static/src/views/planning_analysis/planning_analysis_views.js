// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { graphView } from "@web/views/graph/graph_view";
import { GraphRenderer } from "@web/views/graph/graph_renderer";
import { pivotView } from "@web/views/pivot/pivot_view";
import { PivotRenderer } from "@web/views/pivot/pivot_renderer";

function openPlanningSlotsDrilldown(actionService, title, domain, context, newWindow) {
    actionService.doAction(
        {
            type: "ir.actions.act_window",
            name: title,
            res_model: "planning.slot",
            views: [
                [false, "list"],
                [false, "form"],
            ],
            view_mode: "list",
            target: "current",
            context,
            domain,
        },
        { newWindow }
    );
}

export class PlanningAnalysisPivotRenderer extends PivotRenderer {
    openView(domain, _views, context, newWindow) {
        openPlanningSlotsDrilldown(
            this.actionService,
            this.model.metaData.title,
            domain,
            context,
            newWindow
        );
    }
}

function formatAxisHours(value) {
    const num = Number(value) || 0;
    const sign = num < 0 ? "-" : "";
    const mins = Math.round(Math.abs(num) * 60);
    const h = Math.floor(mins / 60);
    const m = mins % 60;
    return m === 0 ? `${sign}${h}h` : `${sign}${h}h ${m}m`;
}

export class PlanningAnalysisGraphRenderer extends GraphRenderer {
    formatValue(value, measure, allIntegers = true) {
        if (measure === "allocated_hours") {
            return formatAxisHours(value);
        }
        return super.formatValue(value, measure, allIntegers);
    }

    openView(domain, _views, context, newWindow) {
        openPlanningSlotsDrilldown(
            this.actionService,
            this.model.metaData.title,
            domain,
            context,
            newWindow
        );
    }
}

const viewRegistry = registry.category("views");

viewRegistry.add("planning_slot_analysis_pivot", {
    ...pivotView,
    Renderer: PlanningAnalysisPivotRenderer,
});

viewRegistry.add("planning_slot_analysis_graph", {
    ...graphView,
    Renderer: PlanningAnalysisGraphRenderer,
});

viewRegistry.add("planning_pivot", {
    ...pivotView,
});

viewRegistry.add("planning_graph", {
    ...graphView,
});
