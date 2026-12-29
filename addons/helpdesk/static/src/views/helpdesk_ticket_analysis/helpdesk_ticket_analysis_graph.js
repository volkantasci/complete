// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { GraphRenderer } from "@web/views/graph/graph_renderer";
import { graphView } from "@web/views/graph/graph_view";

import { HelpdeskTicketAnalysisMixin } from "./helpdesk_ticket_analysis_utils";

export class HelpdeskTicketAnalysisGraphRenderer extends HelpdeskTicketAnalysisMixin(
    GraphRenderer
) {}

export const helpdeskTicketAnalysisGraphView = {
    ...graphView,
    Renderer: HelpdeskTicketAnalysisGraphRenderer,
};

registry.category("views").add("helpdesk_ticket_analysis_graph", helpdeskTicketAnalysisGraphView);
