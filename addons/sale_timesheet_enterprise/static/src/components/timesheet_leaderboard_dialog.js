// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

export class TimesheetLeaderboardDialog extends Component {
    static template = "sale_timesheet_enterprise.TimesheetLeaderboardDialog";
    static props = {
        dateStart: { type: String, optional: true },
        dateStop: { type: String, optional: true },
        title: { type: String, optional: true },
        close: { type: Function, optional: true },
    };

    setup() {
        this.leaderboardService = useService("timesheet_leaderboard");
        this.state = useState(this.leaderboardService.state);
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
