// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, t, useProps } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { formatFloat, formatInteger } from "@web/views/fields/formatters";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { COHORT_INTERVAL_OPTIONS } from "./cohort_arch_parser";

const formatters = registry.category("formatters");

export class CompleteCohortRenderer extends Component {
    static template = "web_cohort.CohortRenderer";
    static components = { Dropdown, DropdownItem };

    props = useProps({
        model: t.object(),
        onMeasureSelected: t.function(),
        onIntervalSelected: t.function(),
        onDownloadExcel: t.function(),
        onRowClicked: t.function(),
    });

    get meta() {
        return this.props.model.metaData;
    }

    get data() {
        return this.props.model.data || { rows: [], avg: { avg_value: 0, columns_avg: {} } };
    }

    get hasData() {
        return this.props.model.hasData();
    }

    get isSample() {
        return Boolean(this.props.model.useSampleModel);
    }

    get intervals() {
        return COHORT_INTERVAL_OPTIONS;
    }

    get activeIntervalLabel() {
        return this.props.model.activeIntervalLabel;
    }

    get activeMeasureObj() {
        return this.props.model.activeMeasureObj;
    }

    get numericMeasures() {
        return this.meta.measures.filter((m) => m.name !== "__count");
    }

    get countMeasure() {
        return this.meta.measures.find((m) => m.name === "__count");
    }

    get visibleRows() {
        return (this.data.rows || []).map((row) => ({
            ...row,
            visibleCols: (row.columns || []).filter((c) => c.percentage !== ""),
        }));
    }

    get visibleColIndices() {
        const rows = this.visibleRows;
        if (!rows.length) {
            return [];
        }
        let maxLen = 0;
        for (const r of rows) {
            if (r.visibleCols.length > maxLen) {
                maxLen = r.visibleCols.length;
            }
        }
        const indices = [];
        for (let i = 0; i < maxLen; i++) {
            indices.push(i);
        }
        return indices;
    }

    get stopHeaderTitle() {
        return `${this.meta.dateStopString} - ${_t("By")} ${this.activeIntervalLabel}`;
    }

    getOffsetLabel(idx) {
        if (this.meta.timeline === "backward") {
            return String(idx - 15);
        }
        return `+${idx}`;
    }

    formatPct(rawPct) {
        if (rawPct === "" || rawPct === null || rawPct === undefined || rawPct === "-") {
            return "";
        }
        const n = Number(rawPct);
        if (!Number.isFinite(n)) {
            return "";
        }
        if (Math.abs(n - Math.round(n)) < 0.0001) {
            return `${Math.round(n)}%`;
        }
        return `${n.toFixed(1)}%`;
    }

    formatMeasureValue(val) {
        if (val === "" || val === null || val === undefined || val === "-") {
            return "-";
        }
        const mObj = this.activeMeasureObj;
        const num = Number(val);
        if (!Number.isFinite(num)) {
            return String(val);
        }
        if (mObj && mObj.widget && formatters.contains(mObj.widget)) {
            try {
                return formatters.get(mObj.widget)(num, { field: this.meta.fields[mObj.name] });
            } catch {
                // Fall through to default formatting
            }
        }
        if (!mObj || mObj.name === "__count" || mObj.type === "integer" || mObj.type === "many2one") {
            return formatInteger(Math.round(num));
        }
        return formatFloat(num, { digits: mObj.digits || [false, 2] });
    }

    getPillStyle(rawPct) {
        const pct = Math.max(0, Math.min(100, Number(rawPct || 0)));
        const alpha = (pct / 100).toFixed(4);
        const textColor = pct > 50 ? "#ffffff" : "inherit";
        return `background-color: rgba(0, 160, 157, ${alpha}); color: ${textColor};`;
    }

    getCellTooltip(col) {
        const mLabel = this.activeMeasureObj ? this.activeMeasureObj.string : _t("Count");
        const isChurn = this.meta.mode === "churn";
        const rawVal = isChurn ? col.churn_value : col.value;
        const formatted = this.formatMeasureValue(rawVal);
        const period = col.period || "";
        return period ? `${period}\n${mLabel}: ${formatted}` : `${mLabel}: ${formatted}`;
    }

    getColAvgText(colIdx) {
        const map = (this.data.avg && this.data.avg.columns_avg) || {};
        const entry = map[String(colIdx)] || map[colIdx];
        if (!entry || !entry.count) {
            return "";
        }
        return this.formatPct(entry.percentage);
    }

    onRowClick(ev, row) {
        if (this.meta.disableLinking || this.isSample) {
            return;
        }
        const openInNewTab = ev.button === 1 || ev.ctrlKey || ev.metaKey;
        this.props.onRowClicked(row, openInNewTab);
    }

    onRowAuxClick(ev, row) {
        if (ev.button === 1) {
            ev.preventDefault();
            this.onRowClick(ev, row);
        }
    }
}
