// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, onWillUpdateProps, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { CogMenu } from "@web/search/cog_menu/cog_menu";
import { Layout } from "@web/search/layout";
import { SearchBar } from "@web/search/search_bar/search_bar";
import { useSearchBarToggler } from "@web/search/search_bar/search_bar_toggler";
import { standardViewProps } from "@web/views/standard_view_props";

function shiftIsoDate(isoDate, span, direction) {
    const [y, m, d] = isoDate.split("-").map(Number);
    const dt = new Date(Date.UTC(y, m - 1, d));
    if (span === "year") {
        dt.setUTCFullYear(dt.getUTCFullYear() + direction);
    } else if (span === "month") {
        dt.setUTCDate(1);
        dt.setUTCMonth(dt.getUTCMonth() + direction);
    } else {
        dt.setUTCDate(dt.getUTCDate() + 7 * direction);
    }
    return dt.toISOString().slice(0, 10);
}

export class CompleteGridController extends Component {
    static template = "complete_web_grid.GridController";
    static components = { CogMenu, Layout, SearchBar };
    props = useProps({
        ...standardViewProps,
        archInfo: t.object(),
    });

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.notification = useService("notification");
        this.searchBarToggler = useSearchBarToggler();

        this.state = proxy({
            loading: true,
            span: this.props.archInfo.defaultSpan || "week",
            anchor: null,
            data: null,
            editingKey: null,
            editingValue: "",
        });

        onWillStart(async () => {
            await this.loadData(this.props);
        });

        onWillUpdateProps(async (nextProps) => {
            await this.loadData(nextProps);
        });
    }

    get rowFields() {
        const activeGroupBy = this.props.groupBy || [];
        if (activeGroupBy.length) {
            return activeGroupBy.map((g) => g.split(":")[0]);
        }
        return this.props.archInfo.rowFields;
    }

    async loadData(props = this.props) {
        this.state.loading = true;
        try {
            const result = await this.orm.call(
                props.resModel,
                "complete_grid_read",
                [
                    props.domain || [],
                    this.rowFields,
                    props.archInfo.colField,
                    props.archInfo.measureField,
                    this.state.span,
                    this.state.anchor,
                ],
                { context: props.context || {} }
            );
            this.state.data = result;
            this.state.anchor = result.anchor;
        } finally {
            this.state.loading = false;
        }
    }

    async setSpan(span) {
        if (this.state.span === span) {
            return;
        }
        this.state.span = span;
        this.state.editingKey = null;
        await this.loadData();
    }

    async stepPeriod(direction) {
        const current = this.state.anchor || new Date().toISOString().slice(0, 10);
        this.state.anchor = shiftIsoDate(current, this.state.span, direction);
        this.state.editingKey = null;
        await this.loadData();
    }

    async goToday() {
        this.state.anchor = null;
        this.state.editingKey = null;
        await this.loadData();
    }

    cellKey(rowKey, colIdx) {
        return `${rowKey}::${colIdx}`;
    }

    startEdit(row, colIdx) {
        if (!this.props.archInfo.editable) {
            this.openCellRecords(row, colIdx);
            return;
        }
        this.state.editingKey = this.cellKey(row.key, colIdx);
        this.state.editingValue = String(row.values[colIdx] || 0);
    }

    onEditInput(ev) {
        this.state.editingValue = ev.target.value;
    }

    onEditKeydown(ev, row, colIdx) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.commitEdit(row, colIdx);
        } else if (ev.key === "Escape") {
            ev.preventDefault();
            this.state.editingKey = null;
        }
    }

    async commitEdit(row, colIdx) {
        const key = this.cellKey(row.key, colIdx);
        if (this.state.editingKey !== key) {
            return;
        }
        const parsed = parseFloat(this.state.editingValue);
        this.state.editingKey = null;
        if (Number.isNaN(parsed)) {
            return;
        }
        const oldVal = Number(row.values[colIdx] || 0);
        if (Math.abs(parsed - oldVal) < 1e-6) {
            return;
        }
        const col = this.state.data.columns[colIdx];
        try {
            await this.orm.call(
                this.props.resModel,
                "complete_grid_adjust",
                [
                    this.props.domain || [],
                    row.domain,
                    this.props.archInfo.colField,
                    col.start,
                    col.end,
                    this.props.archInfo.measureField,
                    parsed,
                    oldVal,
                ],
                { context: this.props.context || {} }
            );
            await this.loadData();
        } catch (err) {
            this.notification.add(err.message || _t("Could not update grid cell."), {
                type: "danger",
            });
        }
    }

    openCellRecords(row, colIdx) {
        const col = this.state.data.columns[colIdx];
        const colField = this.props.archInfo.colField;
        const domain = [
            ...(this.props.domain || []),
            ...row.domain,
            [colField, ">=", col.start],
            [colField, "<", col.end],
        ];
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: `${row.label} (${col.label})`,
            res_model: this.props.resModel,
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain,
            context: this.props.context || {},
        });
    }

    formatNumber(val) {
        const num = Number(val || 0);
        if (Math.abs(num) < 1e-6) {
            return "0";
        }
        return Number.isInteger(num) ? String(num) : num.toFixed(2);
    }
}
