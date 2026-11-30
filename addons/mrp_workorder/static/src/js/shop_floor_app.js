// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

export class CompleteMrpShopFloorApp extends Component {
    static template = "mrp_workorder.CompleteMrpShopFloorApp";
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");

        this.state = proxy({
            loading: true,
            dashboard: {
                company_name: "",
                operator_name: "",
                workcenters: [],
                active_workcenter_id: false,
                workorders: [],
            },
            measureInputs: {},
            productionFilter: false,
        });

        onWillStart(async () => {
            const params = this.props.action?.params || {};
            this.state.productionFilter = params.production_id || false;
            await this.loadDashboard(params.workcenter_id || false);
        });
    }

    async loadDashboard(workcenterId = false) {
        this.state.loading = true;
        try {
            this.state.dashboard = await this.orm.call(
                "mrp.workorder",
                "complete_shopfloor_dashboard",
                [workcenterId, this.state.productionFilter]
            );
        } finally {
            this.state.loading = false;
        }
    }

    selectWorkcenter(wcId) {
        this.state.productionFilter = false;
        this.loadDashboard(wcId);
    }

    async startWorkorder(wo) {
        const res = await this.orm.call("mrp.workorder", "complete_shopfloor_start", [
            wo.id,
            this.state.dashboard.active_workcenter_id,
        ]);
        this.state.dashboard = res.dashboard;
        this.notification.add(res.message, { type: "success" });
    }

    async pauseWorkorder(wo) {
        const res = await this.orm.call("mrp.workorder", "complete_shopfloor_pause", [
            wo.id,
            this.state.dashboard.active_workcenter_id,
        ]);
        this.state.dashboard = res.dashboard;
        this.notification.add(res.message, { type: "info" });
    }

    async finishWorkorder(wo) {
        const res = await this.orm.call("mrp.workorder", "complete_shopfloor_finish", [
            wo.id,
            this.state.dashboard.active_workcenter_id,
        ]);
        this.state.dashboard = res.dashboard;
        this.notification.add(res.message, { type: "success" });
    }

    onMeasureInput(stepId, ev) {
        this.state.measureInputs[stepId] = ev.target.value;
    }

    async recordStep(step, result = "pass") {
        let measureVal = false;
        if (step.step_type === "measure") {
            const raw = this.state.measureInputs[step.id];
            measureVal = raw !== undefined && raw !== "" ? parseFloat(raw) : step.measure_value;
        }
        const res = await this.orm.call("mrp.workorder", "complete_shopfloor_step", [
            step.id,
            result,
            measureVal,
            this.state.dashboard.active_workcenter_id,
        ]);
        this.state.dashboard = res.dashboard;
        this.notification.add(res.message, {
            type: res.result === "fail" ? "warning" : "success",
        });
    }

    async scrapProduct(wo) {
        const res = await this.orm.call("mrp.workorder", "complete_shopfloor_scrap", [
            wo.id,
            wo.product_id,
            1.0,
            this.state.dashboard.active_workcenter_id,
        ]);
        this.state.dashboard = res.dashboard;
        this.notification.add(res.message, { type: "warning" });
    }
}

registry.category("actions").add("complete_mrp_shop_floor_app", CompleteMrpShopFloorApp);
