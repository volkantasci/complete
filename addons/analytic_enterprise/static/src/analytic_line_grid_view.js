// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { gridView } from "@web_grid/grid_view";
import { AnalyticLineGridModel } from "./analytic_line_grid_model";

export const analyticLineGridView = {
    ...gridView,
    Model: AnalyticLineGridModel,
};

registry.category("views").add("analytic_line_grid", analyticLineGridView);