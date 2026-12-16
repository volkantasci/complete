// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";

export class TimesheetLeaderboardDialog extends Component {  // ranking dialog
    static template = "sale_timesheet_enterprise.TimesheetLeaderboardDialog";
    static components = { Dialog };
    props = useProps({
        dateStart: t.string().optional(),
        dateStop: t.string().optional(),
        title: t.string().optional(),
        close: t.function().optional(),
        size: t.string().optional(),
    });

    setup() {
        this.leaderboardService = useService("timesheet_leaderboard");
        this.state = proxy({
            ranking: [],
            tip: null,
            loading: true,
        });
        onWillStart(async () => {
            const res = await this.leaderboardService.fetchRanking(
                this.props.dateStart,
                this.props.dateStop,
                true
            );
            this.state.ranking = res.allRanking || res.ranking || [];
            this.state.tip = res.tip || null;
            this.state.loading = false;
        });
    }

    get ranking() {
        return this.state.ranking || [];
    }

    get tip() {
        return this.state.tip;
    }
}
