// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, t, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { TimesheetLeaderboardDialog } from "./timesheet_leaderboard_dialog";

export class TimesheetKpi extends Component {  // kpi stats widget
    static template = "sale_timesheet_enterprise.TimesheetKpi"; // header template
    props = useProps({
        dateStart: t.string().optional(),
        dateStop: t.string().optional(),
    });

    setup() {
        this.kpiService = useService("timesheet_kpi");
        this.state = this.kpiService.state;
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

export class TimesheetLeaderboard extends Component {  // podium widget
    static template = "sale_timesheet_enterprise.TimesheetLeaderboard"; // podium template
    props = useProps({
        dateStart: t.string().optional(),
        dateStop: t.string().optional(),
    });

    setup() {
        this.dialog = useService("dialog");
        this.leaderboardService = useService("timesheet_leaderboard");
        this.state = this.leaderboardService.state;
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
        this.dialog.add(TimesheetLeaderboardDialog, {  // full ranking modal
            dateStart: this.props.dateStart,
            dateStop: this.props.dateStop,
            title: "Billable Time Leaderboard",
            size: "md",
        });
    }
}

export class TimesheetKpiLeaderboardHeader extends Component {  // header wrapper
    static template = "sale_timesheet_enterprise.TimesheetKpiLeaderboardHeader"; // wrapper template
    static components = { TimesheetKpi, TimesheetLeaderboard }; // child widgets
    props = useProps({
        dateStart: t.string().optional(),
        dateStop: t.string().optional(),
    });

    setup() {
        this.kpiService = useService("timesheet_kpi");
        this.state = this.kpiService.state;
        onWillStart(async () => {
            await this.kpiService.refresh(this.props.dateStart, this.props.dateStop);
        });
    }

    get data() {
        return this.state.data || {};
    }
}
