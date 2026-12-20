// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, t, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { EsgGraphDashboard } from "@esg/components/dashboard/esg_dashboard";

const SexParityBase = Component;

export class EsgHrSexParityBox extends SexParityBase {
    static template = ("esg_hr." + "SexParityBox");
    static components = { EsgGraphDashboard: EsgGraphDashboard };

    props = useProps({
        data: t.object(),
    });

    setup() {
        this.action = useService("action");
    }

    get box() {
        return this.props.data.sex_parity_box || {};
    }

    get chartConfig() {
        return this.box.chart || {
            type: "pie",
            data: { labels: [], datasets: [] },
            options: { responsive: true, maintainAspectRatio: false },
        };
    }

    get payGapDisplay() {
        return this.box.pay_gap_display || "n/a";
    }

    openSexParity() {
        this.action.doAction("esg_hr.action_esg_employee_report_sex_parity");
    }
}

