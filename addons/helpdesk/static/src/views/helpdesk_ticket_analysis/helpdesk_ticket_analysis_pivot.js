// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { PivotRenderer } from "@web/views/pivot/pivot_renderer";
import { pivotView } from "@web/views/pivot/pivot_view";

import { HelpdeskTicketAnalysisMixin } from "./helpdesk_ticket_analysis_utils";

export class HelpdeskTicketAnalysisPivotRenderer extends HelpdeskTicketAnalysisMixin(
    PivotRenderer
) {}

export const helpdeskTicketAnalysisPivotView = {
    ...pivotView,
    Renderer: HelpdeskTicketAnalysisPivotRenderer,
};

registry.category("views").add("helpdesk_ticket_analysis_pivot", helpdeskTicketAnalysisPivotView);
