// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { CompleteCohortController } from "@web_cohort/cohort_controller";
import { completeCohortView } from "@web_cohort/cohort_view";

import { remapAnalysisDomain } from "./helpdesk_ticket_analysis_utils";

export class HelpdeskTicketAnalysisCohortController extends CompleteCohortController {
    onRowClicked(row, newWindow = false) {
        const meta = this.model.metaData;
        if (meta.disableLinking || this.model.useSampleModel) {
            return;
        }
        const combined = [...(this.props.domain || []), ...(row.domain || [])];
        const ticketDomain = remapAnalysisDomain(combined);
        this.actionService.doAction(
            {
                type: "ir.actions.act_window",
                name: meta.title,
                res_model: "helpdesk.ticket",
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                view_mode: "list,form",
                target: "current",
                domain: ticketDomain,
                context: { ...(this.props.context || {}) },
            },
            { newWindow }
        );
    }
}

export const helpdeskTicketAnalysisCohortView = {
    ...completeCohortView,
    Controller: HelpdeskTicketAnalysisCohortController,
};

registry.category("views").add("helpdesk_ticket_analysis_cohort", helpdeskTicketAnalysisCohortView);
