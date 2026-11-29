// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, onWillUpdateProps, proxy, t, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { CogMenu } from "@web/search/cog_menu/cog_menu";
import { Layout } from "@web/search/layout";
import { SearchBar } from "@web/search/search_bar/search_bar";
import { useSearchBarToggler } from "@web/search/search_bar/search_bar_toggler";
import { standardViewProps } from "@web/views/standard_view_props";

const INTERVALS = [
    { key: "day", label: "Day" },
    { key: "week", label: "Week" },
    { key: "month", label: "Month" },
    { key: "year", label: "Year" },
];

export class CompleteCohortController extends Component {
    static template = "complete_web_cohort.CohortController";
    static components = { CogMenu, Layout, SearchBar };
    props = useProps({
        ...standardViewProps,
        archInfo: t.object(),
    });

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.searchBarToggler = useSearchBarToggler();
        this.intervals = INTERVALS;

        this.state = proxy({
            loading: true,
            interval: this.props.archInfo.interval || "month",
            mode: this.props.archInfo.mode || "retention",
            measure: this.props.archInfo.measure || "__count",
            data: null,
        });

        onWillStart(async () => {
            await this.loadData(this.props);
        });

        onWillUpdateProps(async (nextProps) => {
            await this.loadData(nextProps);
        });
    }

    async loadData(props = this.props) {
        this.state.loading = true;
        try {
            this.state.data = await this.orm.call(
                props.resModel,
                "complete_cohort_read",
                [
                    props.domain || [],
                    props.archInfo.dateStart,
                    props.archInfo.dateStop,
                    this.state.measure,
                    this.state.interval,
                    this.state.mode,
                    props.archInfo.timeline || "forward",
                    16,
                ],
                { context: props.context || {} }
            );
        } finally {
            this.state.loading = false;
        }
    }

    async setInterval(interval) {
        if (this.state.interval === interval) {
            return;
        }
        this.state.interval = interval;
        await this.loadData();
    }

    async setMode(mode) {
        if (this.state.mode === mode) {
            return;
        }
        this.state.mode = mode;
        await this.loadData();
    }

    async onMeasureChange(ev) {
        this.state.measure = ev.target.value;
        await this.loadData();
    }

    cellStyle(cell) {
        if (cell.future || cell.percentage === null || cell.percentage === undefined) {
            return "";
        }
        const ratio = Math.max(0.05, Math.min(1, Number(cell.percentage) / 100));
        const alpha = (0.1 + ratio * 0.55).toFixed(2);
        const rgb =
            this.state.mode === "churn"
                ? "var(--bs-danger-rgb, 220, 53, 69)"
                : "var(--bs-primary-rgb, 113, 75, 103)";
        return `background-color: rgba(${rgb}, ${alpha});`;
    }

    openRecords(title, ids) {
        if (this.props.archInfo.disableLinking || !ids || !ids.length) {
            return;
        }
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: title,
            res_model: this.props.resModel,
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain: [["id", "in", ids]],
            context: this.props.context || {},
        });
    }

    formatMeasure(val) {
        const num = Number(val || 0);
        return Number.isInteger(num) ? String(num) : num.toFixed(2);
    }
}
