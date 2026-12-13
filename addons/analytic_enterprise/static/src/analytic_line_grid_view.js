// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { gridView } from "@web_grid/grid_view";
import { GridController } from "@web_grid/grid_controller";
import { CompleteAnalyticGridModel } from "./analytic_line_grid_model";

export class CompleteAnalyticGridController extends GridController {
    static Model = CompleteAnalyticGridModel;
}

export const completeAnalyticGridView = {
    ...gridView,
    Controller: CompleteAnalyticGridController,
    Model: CompleteAnalyticGridModel,
};

registry.category("views").add("analytic_line_grid", completeAnalyticGridView);