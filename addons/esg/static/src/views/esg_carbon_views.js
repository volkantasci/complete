// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { graphView } from "@web/views/graph/graph_view";
import { pivotView } from "@web/views/pivot/pivot_view";

export const esgCarbonEmissionGraphView = { ...graphView };
registry.category("views").add("esg_carbon_emission_graph", esgCarbonEmissionGraphView);

export const esgCarbonEmissionPivotView = { ...pivotView };
registry.category("views").add("esg_carbon_emission_pivot", esgCarbonEmissionPivotView);
