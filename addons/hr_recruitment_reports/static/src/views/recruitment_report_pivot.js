// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { PivotRenderer } from "@web/views/pivot/pivot_renderer";
import { pivotView } from "@web/views/pivot/pivot_view";

export class RecruitmentReportPivotRenderer
    extends PivotRenderer {
    onOpenView(cell, newWindow) {
        if (cell.value === undefined || this.model.metaData.disableLinking) {
            return;
        }
        const context = Object.assign({}, this.model.searchParams.context);
        Object.keys(context).forEach((key) => {
            if (key === "group_by" || key.startsWith("search_default_")) {
                delete context[key];
            }
        });
        const { views = [] } = this.env.config;
        this.views = ["list", "form"].map((viewType) => {
            const view = views.find((entry) => entry[1] === viewType);
            return [view ? view[0] : false, viewType];
        });
        const group = {
            rowValues: cell.groupId[0],
            colValues: cell.groupId[1],
        };
        const domain = [...this.model.getGroupDomain(group)];
        const measureField = this.model.metaData.fields[cell.measure];
        if (measureField && measureField.aggregator === "sum") {
            domain.unshift([cell.measure, "=", true]);
        }
        this.openView(domain, this.views, context, newWindow);
    }
}

export const recruitmentReportPivotView = {
    ...pivotView,
    "Renderer": RecruitmentReportPivotRenderer,
};

registry
    .category("views")
    .add("recruitment_report_pivot", recruitmentReportPivotView);
