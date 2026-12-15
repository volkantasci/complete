// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, t, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

export class TimesheetLeaderboardDialog extends Component {  // ranking dialog
    static template = "sale_timesheet_enterprise.TimesheetLeaderboardDialog"; // dialog template
    props = useProps({
        dateStart: t.string().optional(),
        dateStop: t.string().optional(),
        title: t.string().optional(),
        close: t.function().optional(),
        size: t.string().optional(),
    });

    setup() {
        this.leaderboardService = useService("timesheet_leaderboard");
        this.state = this.leaderboardService.state;
        onWillStart(async () => {
            await this.leaderboardService.refresh(
                this.props.dateStart,
                this.props.dateStop,
                true
            );
        });
    }

    get ranking() {
        return this.state.ranking || [];
    }

    get tip() {
        return this.state.tip;
    }
}
