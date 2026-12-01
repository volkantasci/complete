// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";

import { HelpdeskTeamTarget } from "../helpdesk_team_target/helpdesk_team_target";

export class HelpdeskDashboard extends Component {
    static template = "helpdesk.HelpdeskDashboard";
    static components = { HelpdeskTeamTarget };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = proxy({
            data: null,
        });
        onWillStart(async () => {
            await this.fetchDashboard();
        });
    }

    async fetchDashboard() {
        this.state.data = await this.orm.call("helpdesk.team", "retrieve_dashboard", []);
    }

    get data() {
        return this.state.data || {};
    }

    get showSla() {
        return Boolean(this.data.helpdesk_sla_enable);
    }

    get isSample() {
        return Boolean(this.data.show_demo);
    }

    formatHours(hoursVal) {
        const totalMinutes = Math.round((Number(hoursVal) || 0) * 60);
        if (totalMinutes <= 0) {
            return "0h";
        }
        const h = Math.floor(totalMinutes / 60);
        const m = totalMinutes % 60;
        if (m === 0) {
            return `${h}h`;
        }
        if (h === 0) {
            return `${m}m`;
        }
        return `${h}h ${m}m`;
    }

    formatRate(rate) {
        if (rate === false || rate === null || rate === undefined || rate < 0) {
            return "/ %";
        }
        return `${Number(rate).toFixed(2)} %`;
    }

    formatRating(rating) {
        if (!rating || rating <= 0) {
            return "/";
        }
        return `${Number(rating).toFixed(1)} / 5`;
    }

    getOpenTileClass(count) {
        return count > 0 ? "btn-primary" : "btn-light bg-100";
    }

    getFailedTileClass(count) {
        return count > 0 ? "btn-warning" : "btn-light bg-100";
    }

    getTodayPerfClass(value, target) {
        if (value === false || value === null || value === undefined || value <= 0) {
            return "btn-light bg-100";
        }
        return value >= target ? "btn-success" : "btn-light bg-100";
    }

    get7DaysPerfClass(value, target) {
        if (value === false || value === null || value === undefined || value <= 0) {
            return "btn-light bg-100";
        }
        return value >= target ? "btn-success" : "btn-warning";
    }

    async updateTarget(fieldName, newValue) {
        if (this.isSample) {
            return;
        }
        await this.orm.write("res.users", [user.userId], { [fieldName]: newValue });
        await this.fetchDashboard();
    }

    async openMyTickets(extraFilters = {}) {
        if (this.isSample) {
            return;
        }
        const context = {
            search_default_my_ticket: true,
            search_default_is_open: true,
            default_user_id: user.userId,
            ...extraFilters,
        };
        await this.action.doAction("helpdesk.helpdesk_ticket_action_main_my", {
            additionalContext: context,
        });
    }

    async openClosedTickets(period) {
        if (this.isSample) {
            return;
        }
        const context = {
            search_default_my_ticket: true,
            search_default_is_closed: true,
            search_default_is_open: false,
        };
        if (period === "today") {
            context.search_default_closed_today = true;
        } else if (period === "7days") {
            context.search_default_closed_last_7_days = true;
        }
        await this.action.doAction("helpdesk.helpdesk_ticket_action_main_my", {
            additionalContext: context,
        });
    }

    async openSlaSuccess(period) {
        if (this.isSample) {
            return;
        }
        const context = {
            search_default_my_ticket: true,
            search_default_is_closed: true,
            search_default_is_open: false,
            search_default_sla_success: true,
        };
        if (period === "today") {
            context.search_default_closed_today = true;
        } else if (period === "7days") {
            context.search_default_closed_last_7_days = true;
        }
        await this.action.doAction("helpdesk.helpdesk_ticket_action_main_my", {
            additionalContext: context,
        });
    }

    async openAnalysis(extraContext = {}) {
        if (this.isSample) {
            return;
        }
        await this.action.doAction("helpdesk.helpdesk_ticket_analysis_action", {
            additionalContext: {
                search_default_my_ticket: true,
                search_default_is_open: true,
                ...extraContext,
            },
        });
    }

    async openRatings(period) {
        if (this.isSample) {
            return;
        }
        const method = period === "today" ? "action_view_rating_today" : "action_view_rating_7days";
        const action = await this.orm.call("helpdesk.team", method, []);
        await this.action.doAction(action);
    }

    get closedTargetLabel() {
        return _t("Closed Tickets");
    }
}
