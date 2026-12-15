// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { TimesheetLeaderboardDialog } from "./timesheet_leaderboard_dialog";

export class TimesheetKpi extends Component {
    static template = "sale_timesheet_enterprise.TimesheetKpi";
    static props = {
        dateStart: { type: String, optional: true },
        dateStop: { type: String, optional: true },
    };

    setup() {
        this.kpiService = useService("timesheet_kpi");
        this.state = useState(this.kpiService.state);
        onWillStart(async () => {
            await this.kpiService.refresh(this.props.dateStart, this.props.dateStop);
        });
    }

    get data() {
        return this.state.data || {};
    }

    get isBelowTarget() {
        return Boolean(
            this.data.below_target ||
                (this.data.billable_target > 0 && this.data.billing_rate < 100)
        );
    }
}

export class TimesheetLeaderboard extends Component {
    static template = "sale_timesheet_enterprise.TimesheetLeaderboard";
    static props = {
        dateStart: { type: String, optional: true },
        dateStop: { type: String, optional: true },
    };

    setup() {
        this.dialog = useService("dialog");
        this.leaderboardService = useService("timesheet_leaderboard");
        this.state = useState(this.leaderboardService.state);
        onWillStart(async () => {
            await this.leaderboardService.refresh(
                this.props.dateStart,
                this.props.dateStop,
                false
            );
        });
    }

    get ranking() {
        return this.state.ranking || [];
    }

    get podium() {
        return this.ranking.slice(0, 3);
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

export class TimesheetKpiLeaderboardHeader extends Component {
    static template = "sale_timesheet_enterprise.TimesheetKpiLeaderboardHeader";
    static components = { TimesheetKpi, TimesheetLeaderboard };
    static props = {
        dateStart: { type: String, optional: true },
        dateStop: { type: String, optional: true },
    };

    setup() {
        this.kpiService = useService("timesheet_kpi");
        this.state = useState(this.kpiService.state);
        onWillStart(async () => {
            await this.kpiService.refresh(this.props.dateStart, this.props.dateStop);
        });
    }

    get data() {
        return this.state.data || {};
    }
}
