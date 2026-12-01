// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { GraphRenderer } from "@web/views/graph/graph_renderer";
import { graphView } from "@web/views/graph/graph_view";

import { remapAnalysisDomain } from "./helpdesk_ticket_analysis_utils";

export class HelpdeskTicketAnalysisGraphRenderer extends GraphRenderer {
    openView(domain, views, context, newWindow) {
        const ticketDomain = remapAnalysisDomain(domain);
        this.actionService.doAction(
            {
                type: "ir.actions.act_window",
                name: this.model.metaData.title,
                res_model: "helpdesk.ticket",
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                view_mode: "list,form",
                target: "current",
                domain: ticketDomain,
                context: { ...(context || {}) },
            },
            { newWindow, viewType: "list" }
        );
    }
}

export const helpdeskTicketAnalysisGraphView = {
    ...graphView,
    Renderer: HelpdeskTicketAnalysisGraphRenderer,
};

registry.category("views").add("helpdesk_ticket_analysis_graph", helpdeskTicketAnalysisGraphView);
