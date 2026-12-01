// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { ListRenderer } from "@web/views/list/list_renderer";
import { listView } from "@web/views/list/list_view";

export class HelpdeskTicketListRenderer extends ListRenderer {
    isFieldReadonly(column, record) {
        if (column && column.name === "stage_id") {
            const selection = (this.props.list && this.props.list.selection) || [];
            if (selection.length > 1) {
                const teamIds = new Set(
                    selection
                        .map((rec) => {
                            const team = rec.data && rec.data.team_id;
                            return Array.isArray(team) ? team[0] : team && team.id ? team.id : team;
                        })
                        .filter(Boolean)
                );
                if (teamIds.size > 1) {
                    return true;
                }
            }
        }
        return super.isFieldReadonly(column, record);
    }
}

export const helpdeskTicketListView = {
    ...listView,
    Renderer: HelpdeskTicketListRenderer,
};

registry.category("views").add("helpdesk_ticket_list", helpdeskTicketListView);
