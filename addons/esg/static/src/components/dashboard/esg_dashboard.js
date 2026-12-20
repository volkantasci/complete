// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { cookie } from "@web/core/browser/cookie";
import { getCustomColor } from "@web/core/colors/colors";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { useChart } from "@web/core/utils/chart_hook";
import { useService } from "@web/core/utils/hooks";

const colorScheme = cookie.get("color_scheme");
const chartLabelColor = getCustomColor(colorScheme, "#111827", "#E4E4E5");
const chartGridColor = getCustomColor(colorScheme, "rgba(0, 0, 0, 0.1)", "rgba(255, 255, 255, 0.15)");

export const EsgGraphDashboard = class extends Component {
    static template = "esg." + "GraphDashboard";
    props = useProps({
        chartConfig: t.object(),
    });

    setup() {
        this.chart = useChart(() => this.chartConfig);
    }

    get chartConfig() {
        const config = this.props.chartConfig || {};
        const data = config.data || {};
        const rawOptions = config.options || {};
        const scales = rawOptions.scales || {};
        const chartType = (config.type || "").toLowerCase();
        const isRadial = ["pie", "doughnut", "polararea"].includes(chartType);
        const axisOptions = (axisName) => {
            const axis = scales[axisName] || {};
            return {
                ...axis,
                ticks: { ...(axis.ticks || {}), color: chartLabelColor },
                grid: { ...(axis.grid || {}), color: chartGridColor },
            };
        };
        const legend = rawOptions.plugins?.legend || {};
        const options = {
            responsive: true,
            maintainAspectRatio: false,
            animation: false,
            ...rawOptions,
            plugins: {
                ...(rawOptions.plugins || {}),
                legend: {
                    ...legend,
                    labels: { ...(legend.labels || {}), color: chartLabelColor },
                },
            },
        };
        if (isRadial) {
            const radialScales = Object.fromEntries(
                Object.entries(scales).filter(([axisName]) => axisName !== "x" && axisName !== "y")
            );
            if (Object.keys(radialScales).length) {
                options.scales = radialScales;
            } else {
                delete options.scales;
            }
        } else if (Object.keys(scales).length) {
            const styledScales = {};
            for (const axisName of ["x", "y"]) {
                if (scales[axisName]) {
                    styledScales[axisName] = axisOptions(axisName);
                }
            }
            options.scales = { ...scales, ...styledScales };
        } else {
            delete options.scales;
        }
        return {
            ...config,
            data: { ...data, labels: data.labels || [], datasets: data.datasets || [] },
            options,
        };
    }
}

export const EsgCarbonFootprintBox = class extends Component {
    static template = "esg." + "CarbonFootprintBox";
    static components = { "EsgGraphDashboard": EsgGraphDashboard };
    props = useProps({
        data: t.object(),
        onNew: t.function(),
        onDefine: t.function(),
    });

    get box() {
        return this.props.data.collect_emissions_box || {};
    }

    get chartConfig() {
        return this.box.chart || { type: "bar", data: { labels: [], datasets: [] }, options: {} };
    }
}

export const EsgCarbonAnalyticsBox = class extends Component {
    static template = "esg." + "CarbonAnalyticsBox";
    static components = { "EsgGraphDashboard": EsgGraphDashboard };
    props = useProps({
        data: t.object(),
        onOpenFootprint: t.function(),
    });

    get box() {
        return this.props.data.carbon_analytics_box || {};
    }

    get chartConfig() {
        return this.box.chart || { type: "line", data: { labels: [], datasets: [] }, options: {} };
    }

    get deltaSix() {
        const value = this.box.last_6_months;
        if (value === null || value === undefined) {
            return "n/a";
        }
        return (value >= 0 ? "+" : "") + Number(value).toFixed(2) + "%";
    }

    get deltaYear() {
        const value = this.box.last_year;
        if (value === null || value === undefined) {
            return "n/a";
        }
        return (value >= 0 ? "+" : "") + Number(value).toFixed(2) + "%";
    }

    get deltaSixClass() {
        return Number(this.box.last_6_months) >= 0
            ? "o_esg_delta_positive"
            : "o_esg_delta_negative";
    }
}

export const EsgActionBox = class extends Component {
    static template = "esg." + "ActionBox";
    props = useProps({
        data: t.object(),
        onCreate: t.function(),
        isManager: t.boolean().optional(false),
    });

    get box() {
        return this.props.data.actions_box || {};
    }
}

export const EsgDashboard = class extends Component {
    static template = "esg." + "Dashboard";
    static components = {
        EsgActionBox,
        EsgCarbonAnalyticsBox,
        EsgCarbonFootprintBox,
    };

    props = useProps({
        action: t.object().optional(),
        actionId: t.any().optional(),
        className: t.string().optional(),
        updateActionState: t.function().optional(),
    });

    setup() {
        this.action = useService("action");
        this.orm = useService("orm");
        this.notification = useService("notification");
        let dismissed = false;
        try {
            dismissed = window.localStorage.getItem("esg_onboarding_dismissed") === "1";
        } catch {
            dismissed = false;
        }
        this.state = proxy({
            loading: true,
            error: "",
            data: null,
            showOnboarding: !dismissed,
        });
        onWillStart(async () => {
            await this.loadData();
        });
    }

    async loadData() {
        this.state.loading = true;
        this.state.error = "";
        try {
            this.state.data = await rpc("/esg/dashboard", {});
        } catch (error) {
            this.state.error = error?.message || _t("Unable to load the ESG dashboard.");
        } finally {
            this.state.loading = false;
        }
    }

    dismissOnboarding() {
        this.state.showOnboarding = false;
        try {
            window.localStorage.setItem("esg_onboarding_dismissed", "1");
        } catch {
            // ignore storage errors
        }
    }

    openNewOtherEmission() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: _t("New Other Emission"),
            res_model: "esg.other." + "emission",
            views: [
                [false, "form"],
            ],
            view_mode: "form",
            target: "new",
        });
    }

    openEmissionsToDefine() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: _t("Emissions to Define"),
            res_model: "esg.carbon." + "emission.report",
            views: [
                [false, "list"],
                [false, "form"],
            ],
            view_mode: "list,kanban,graph,pivot,form",
            domain: [["esg_emission_factor_id", "=", false]],
        });
    }

    openCarbonFootprint() {
        this.action.doAction({
            type: "ir.actions.client",
            tag: "account_report",
            name: _t("Carbon Footprint"),
            context: { report_xmlid: "esg.carbon_report" },
        });
    }

    createAction() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: _t("New ESG Action"),
            res_model: "esg.action",
            views: [
                [false, "form"],
            ],
            view_mode: "form",
            target: "new",
        });
    }
}

registry.category("actions").add("esg_dashboard", EsgDashboard, { force: true });
