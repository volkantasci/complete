// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, onWillUpdateProps, proxy, t, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { TimesheetLeaderboardDialog } from "./timesheet_leaderboard_dialog";

const MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];

function formatHoursWhole(val) {
    const num = Number(val || 0);
    return Number.isInteger(num) ? String(num) : String(Math.round(num * 10) / 10);
}

export class TimesheetKpi extends Component {  // kpi stats widget
    static template = "sale_timesheet_enterprise.TimesheetKpi";
    props = useProps({
        data: t.object().optional(),
    });

    get data() {
        return this.props.data || {};
    }

    get workedLabel() {
        return formatHoursWhole(this.data.hours_worked);
    }

    get billableLabel() {
        return formatHoursWhole(this.data.hours_billable);
    }

    get targetLabel() {
        return formatHoursWhole(this.data.billable_target);
    }

    get rateLabel() {
        return `${Math.round(Number(this.data.billing_rate || 0))}%`;
    }

    get isBelowTarget() {
        return Boolean(
            this.data.below_target ||
                (this.data.billable_target > 0 && this.data.billing_rate < 100)
        );
    }
}

export class TimesheetLeaderboard extends Component {  // podium widget
    static template = "sale_timesheet_enterprise.TimesheetLeaderboard";
    props = useProps({
        ranking: t.array().optional(),
        dateStart: t.string().optional(),
        dateStop: t.string().optional(),
    });

    setup() {
        this.dialog = useService("dialog");
    }

    get podium() {
        return (this.props.ranking || []).slice(0, 3);
    }

    openDialog() {
        this.dialog.add(TimesheetLeaderboardDialog, {
            dateStart: this.props.dateStart,
            dateStop: this.props.dateStop,
            title: "Billable Time Leaderboard",
            size: "md",
        });
    }
}

export class TimesheetKpiLeaderboardHeader extends Component {  // header wrapper
    static template = "sale_timesheet_enterprise.TimesheetKpiLeaderboardHeader";
    static components = { TimesheetKpi, TimesheetLeaderboard };
    props = useProps({
        dateStart: t.string().optional(),
        dateStop: t.string().optional(),
    });

    setup() {
        this.kpiService = useService("timesheet_kpi");
        this.leaderboardService = useService("timesheet_leaderboard");
        this.state = proxy({
            data: null,
            ranking: [],
        });
        this._lastKey = null;
        onWillStart(async () => {
            await this._loadForPeriod(this.props.dateStart, this.props.dateStop);
        });
        onWillUpdateProps(async (nextProps) => {
            await this._loadForPeriod(nextProps.dateStart, nextProps.dateStop);
        });
    }

    async _loadForPeriod(dateStart, dateStop) {
        const key = `${dateStart || ""}|${dateStop || ""}`;
        if (this._lastKey === key) {
            return;
        }
        this._lastKey = key;
        const data = await this.kpiService.fetchKpi(dateStart, dateStop);
        this.state.data = data;
        if (data && data.show_leaderboard) {
            const lb = await this.leaderboardService.fetchRanking(dateStart, dateStop, false);
            this.state.ranking = lb.ranking || [];
        } else {
            this.state.ranking = [];
        }
    }

    get data() {
        return this.state.data || {};
    }

    get monthShort() {
        const raw = this.data.date_start;
        if (!raw) {
            return MONTHS[new Date().getMonth()];
        }
        const parts = raw.split("-");
        const idx = Math.max(0, Math.min(11, parseInt(parts[1] || "1", 10) - 1));
        return MONTHS[idx];
    }

    get yearLabel() {
        const raw = this.data.date_start;
        return raw ? raw.slice(0, 4) : String(new Date().getFullYear());
    }
}
