// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { proxy } from "@odoo/owl";
import { localization } from "@web/core/l10n/localization";
import { _t } from "@web/core/l10n/translation";

const WEEKEND_STORAGE_KEY = "grid.isWeekendVisible";

export function isoToday() {
    const d = new Date();
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
}

export function parseIsoDate(iso) {
    const [y, m, d] = String(iso).slice(0, 10).split("-").map(Number);
    return new Date(Date.UTC(y, m - 1, d));
}

export function formatIsoDate(dt) {
    const y = dt.getUTCFullYear();
    const m = String(dt.getUTCMonth() + 1).padStart(2, "0");
    const d = String(dt.getUTCDate()).padStart(2, "0");
    return `${y}-${m}-${d}`;
}

export function addDaysIso(iso, delta) {
    const dt = parseIsoDate(iso);
    dt.setUTCDate(dt.getUTCDate() + delta);
    return formatIsoDate(dt);
}

export function addMonthsIso(iso, delta) {
    const dt = parseIsoDate(iso);
    dt.setUTCDate(1);
    dt.setUTCMonth(dt.getUTCMonth() + delta);
    return formatIsoDate(dt);
}

export function addYearsIso(iso, delta) {
    const dt = parseIsoDate(iso);
    dt.setUTCFullYear(dt.getUTCFullYear() + delta);
    return formatIsoDate(dt);
}

/**
 * Return JS weekday (0=Sun..6=Sat) for locale week start (localization.weekStart: 1=Mon..7=Sun).
 */
function getLocaleWeekStartJsDay() {
    const ws = Number(localization.weekStart || 7);
    return ws === 7 ? 0 : ws % 7;
}

export function buildDateColumns(anchorIso, range, showWeekends) {
    const today = isoToday();
    const anchorDt = parseIsoDate(anchorIso);
    const locale = (localization.code || "en-US").replace("_", "-");
    const weekdayFmt = new Intl.DateTimeFormat(locale, { weekday: "short", timeZone: "UTC" });
    const monthDayFmt = new Intl.DateTimeFormat(locale, {
        month: "short",
        day: "numeric",
        timeZone: "UTC",
    });
    const monthYearFmt = new Intl.DateTimeFormat(locale, {
        month: "short",
        year: "numeric",
        timeZone: "UTC",
    });

    const cols = [];
    let startIso = anchorIso;
    let endIso = anchorIso;

    if (range.span === "day") {
        const wk = anchorDt.getUTCDay();
        const isWeekend = wk === 0 || wk === 6;
        cols.push({
            key: anchorIso,
            start: anchorIso,
            end: anchorIso,
            line1: `${weekdayFmt.format(anchorDt)},`,
            line2: monthDayFmt.format(anchorDt),
            title: `${weekdayFmt.format(anchorDt)}, ${monthDayFmt.format(anchorDt)}`,
            isToday: anchorIso === today,
            isPastOrToday: anchorIso <= today,
            isWeekend,
        });
        return { startIso, endIso, columns: cols, allColumns: cols };
    }

    if (range.span === "year" && range.step === "month") {
        const year = anchorDt.getUTCFullYear();
        startIso = `${year}-01-01`;
        endIso = `${year}-12-31`;
        for (let m = 0; m < 12; m++) {
            const mStart = new Date(Date.UTC(year, m, 1));
            const mEnd = new Date(Date.UTC(year, m + 1, 0));
            const key = `${year}-${String(m + 1).padStart(2, "0")}`;
            const mIso = formatIsoDate(mStart);
            const mEndIso = formatIsoDate(mEnd);
            cols.push({
                key,
                start: mIso,
                end: mEndIso,
                line1: monthYearFmt.format(mStart),
                line2: "",
                title: monthYearFmt.format(mStart),
                isToday: today >= mIso && today <= mEndIso,
                isPastOrToday: mIso <= today,
                isWeekend: false,
            });
        }
        return { startIso, endIso, columns: cols, allColumns: cols };
    }

    let cursor;
    let count;
    if (range.span === "month") {
        const year = anchorDt.getUTCFullYear();
        const month = anchorDt.getUTCMonth();
        cursor = new Date(Date.UTC(year, month, 1));
        const last = new Date(Date.UTC(year, month + 1, 0));
        count = last.getUTCDate();
    } else {
        // Week: align to locale week start (Sunday in en_US -> Sun..Sat)
        const startDay = getLocaleWeekStartJsDay();
        const diff = (anchorDt.getUTCDay() - startDay + 7) % 7;
        cursor = new Date(anchorDt.getTime());
        cursor.setUTCDate(cursor.getUTCDate() - diff);
        count = 7;
    }

    startIso = formatIsoDate(cursor);
    for (let i = 0; i < count; i++) {
        const d = new Date(cursor.getTime());
        d.setUTCDate(cursor.getUTCDate() + i);
        const iso = formatIsoDate(d);
        const wk = d.getUTCDay();
        const isWeekend = wk === 0 || wk === 6;
        cols.push({
            key: iso,
            start: iso,
            end: iso,
            line1: `${weekdayFmt.format(d)},`,
            line2: monthDayFmt.format(d),
            title: `${weekdayFmt.format(d)}, ${monthDayFmt.format(d)}`,
            isToday: iso === today,
            isPastOrToday: iso <= today,
            isWeekend,
        });
        endIso = iso;
    }

    const visibleCols =
        range.step === "day" && !showWeekends ? cols.filter((c) => !c.isWeekend) : cols;
    return { startIso, endIso, columns: visibleCols, allColumns: cols };
}

export class GridModel {
    constructor({ orm, notification, resModel, archInfo, fields, viewId, isMobile }) {
        this.orm = orm;
        this.notification = notification;
        this.resModel = resModel;
        this.archInfo = archInfo;
        this.fields = fields || {};
        this.viewId = viewId || 0;
        this.isMobile = Boolean(isMobile);

        this.state = proxy({
            loading: true,
            anchor: isoToday(),
            activeRangeName: this._resolveInitialRangeName(),
            showWeekends: this._loadWeekendPref(),
            startDate: isoToday(),
            endDate: isoToday(),
            columns: [],
            allColumns: [],
            sections: [], // [{ key, isSection, sectionInfo, rows: [...], colTotals, total, ... }]
            colTotals: [],
            grandTotal: 0,
            maxColTotal: 0,
            unavailability: {},
            extra: {}, // subclass hook data (working hours, overtime, lock dates)
            hasAnyRecords: false,
            groupByFields: [],
            domain: [],
            context: {},
        });
    }

    _scaleStorageKey() {
        return `scaleOf-viewId-${this.viewId || this.resModel}`;
    }

    _loadWeekendPref() {
        try {
            const raw = window.localStorage.getItem(WEEKEND_STORAGE_KEY);
            if (raw === null) {
                return true;
            }
            return raw !== "false";
        } catch {
            return true;
        }
    }

    _saveWeekendPref(val) {
        try {
            window.localStorage.setItem(WEEKEND_STORAGE_KEY, String(Boolean(val)));
        } catch {
            // Ignore storage errors
        }
    }

    _resolveInitialRangeName() {
        const ranges = this.archInfo.ranges;
        // R12: reminder_interval query param overrides stored scale
        try {
            const params = new URLSearchParams(window.location.search);
            const rem = params.get("reminder_interval");
            if (rem === "months" && ranges.some((r) => r.span === "month")) {
                return ranges.find((r) => r.span === "month").name;
            }
            if (rem === "weeks" && ranges.some((r) => r.span === "week")) {
                return ranges.find((r) => r.span === "week").name;
            }
        } catch {
            // Ignore URL parse error
        }
        // Mobile defaults to Day scale (S1 / A1)
        if (this.isMobile && ranges.some((r) => r.span === "day")) {
            return ranges.find((r) => r.span === "day").name;
        }
        try {
            const saved = window.localStorage.getItem(this._scaleStorageKey());
            if (saved && ranges.some((r) => r.name === saved)) {
                return saved;
            }
        } catch {
            // Ignore storage errors
        }
        return this.archInfo.defaultRange || ranges[0].name;
    }

    get activeRange() {
        return (
            this.archInfo.ranges.find((r) => r.name === this.state.activeRangeName) ||
            this.archInfo.ranges[0]
        );
    }

    getInitialAnchor(context = {}) {
        if (context.grid_anchor) {
            return String(context.grid_anchor).slice(0, 10);
        }
        return isoToday();
    }

    /**
     * Filter out unsupported groupBy fields (date/datetime or colField) per E9 / A12.
     */
    sanitizeGroupBy(rawGroupBy = []) {
        const colName = this.archInfo.colField && this.archInfo.colField.name;
        const valid = [];
        let rejected = false;
        for (const item of rawGroupBy || []) {
            const fname = String(item).split(":")[0];
            const fmeta = this.fields[fname];
            if (
                fname === colName ||
                (fmeta && (fmeta.type === "date" || fmeta.type === "datetime"))
            ) {
                rejected = true;
                continue;
            }
            if (fmeta && !valid.includes(fname)) {
                valid.push(fname);
            }
        }
        if (rejected && this.notification) {
            this.notification.add(
                _t("Grouping by a date field or the column axis is not supported in grid view."),
                { type: "warning" }
            );
        }
        return valid;
    }

    getActiveGrouping(rawGroupBy = []) {
        const sanitized = this.sanitizeGroupBy(rawGroupBy);
        if (sanitized.length) {
            // First group becomes section if >= 2 levels and arch originally had a section,
            // or if user explicitly grouped by multiple fields
            if (sanitized.length >= 2) {
                const secName = sanitized[0];
                const secMeta = this.fields[secName] || {};
                const origSec =
                    this.archInfo.sectionField && this.archInfo.sectionField.name === secName
                        ? this.archInfo.sectionField
                        : null;
                return {
                    sectionField: origSec || {
                        name: secName,
                        string: secMeta.string || secName,
                        widget: secMeta.type === "many2one" ? "many2one" : "char",
                        type: secMeta.type || "char",
                        relation: secMeta.relation || null,
                    },
                    rowFields: sanitized.slice(1).map((fn) => {
                        const fm = this.fields[fn] || {};
                        const orig = this.archInfo.rowFields.find((r) => r.name === fn);
                        return (
                            orig || {
                                name: fn,
                                string: fm.string || fn,
                                widget: fm.type === "many2one" ? "many2one" : "char",
                                type: fm.type || "char",
                                relation: fm.relation || null,
                            }
                        );
                    }),
                };
            }
            const onlyName = sanitized[0];
            const fm = this.fields[onlyName] || {};
            const orig =
                (this.archInfo.sectionField && this.archInfo.sectionField.name === onlyName
                    ? this.archInfo.sectionField
                    : null) || this.archInfo.rowFields.find((r) => r.name === onlyName);
            return {
                sectionField: null,
                rowFields: [
                    orig || {
                        name: onlyName,
                        string: fm.string || onlyName,
                        widget: fm.type === "many2one" ? "many2one" : "char",
                        type: fm.type || "char",
                        relation: fm.relation || null,
                    },
                ],
            };
        }
        return {
            sectionField: this.archInfo.sectionField,
            rowFields: this.archInfo.rowFields.filter((r) => !r.invisible),
        };
    }

    async resolveDateColumns(anchorIso, range, showWeekends) {
        return buildDateColumns(anchorIso, range, showWeekends);
    }

    async load({ domain = [], context = {}, groupBy = [], keepAnchor = true } = {}) {
        this.state.loading = true;
        this.state.domain = domain || [];
        this.state.context = context || {};
        if (!keepAnchor) {
            this.state.anchor = this.getInitialAnchor(context);
        }

        const range = this.activeRange;
        const { startIso, endIso, columns, allColumns } = await this.resolveDateColumns(
            this.state.anchor,
            range,
            this.state.showWeekends
        );

        const { sectionField, rowFields } = this.getActiveGrouping(groupBy);
        const nextGroupByFields = [
            ...(sectionField ? [sectionField.name] : []),
            ...rowFields.map((r) => r.name),
        ];

        try {
            const matrix = await this.orm.call(
                this.resModel,
                "web_grid_read_matrix",
                [
                    this.state.domain,
                    rowFields.map((r) => r.name),
                    sectionField ? sectionField.name : false,
                    this.archInfo.colField.name,
                    this.archInfo.measureField,
                    this.archInfo.measureOperator || "sum",
                    this.archInfo.readonlyField || false,
                    this.archInfo.readonlyOperator || "bool_and",
                    startIso,
                    endIso,
                    range.step,
                ],
                { context: this.state.context }
            );

            // Allow subclasses (Timesheets Grid) to fetch unavailability, carry-over rows, working hours
            const extra = await this.fetchExtraData({
                matrix,
                sectionField,
                rowFields,
                startDate: startIso,
                endDate: endIso,
                columns,
                allColumns,
                domain: this.state.domain,
                context: this.state.context,
            });

            const unavail = await this.fetchUnavailability({
                matrix,
                sectionField,
                startDate: startIso,
                endDate: endIso,
                context: this.state.context,
            });

            // Commit columns, metadata, and assembled matrix atomically in one synchronous tick
            this.state.startDate = startIso;
            this.state.endDate = endIso;
            this.state.columns = columns;
            this.state.allColumns = allColumns;
            this.state.groupByFields = nextGroupByFields;
            this.state.extra = extra || {};
            this.state.unavailability = unavail || {};

            this._assembleMatrix({
                matrix,
                sectionField,
                rowFields,
                columns,
                carryOverRows: (extra && extra.carryOverRows) || [],
            });
        } finally {
            this.state.loading = false;
        }
    }

    async fetchExtraData() {
        return {};
    }

    async fetchUnavailability({ matrix, sectionField, startDate, endDate, context }) {
        try {
            const groupby = sectionField ? sectionField.name : "";
            const resIds = sectionField ? matrix.section_ids || [] : [];
            return await this.orm.call(
                this.resModel,
                "grid_unavailability",
                [startDate, endDate, groupby, resIds],
                { context }
            );
        } catch {
            return {};
        }
    }

    isColumnUnavailable(col, sectionResId = false) {
        const unavail = this.state.unavailability || {};
        if (sectionResId && Array.isArray(unavail[sectionResId])) {
            return unavail[sectionResId].includes(col.start);
        }
        if (sectionResId && Array.isArray(unavail[String(sectionResId)])) {
            return unavail[String(sectionResId)].includes(col.start);
        }
        if (Array.isArray(unavail.false)) {
            return unavail.false.includes(col.start);
        }
        if (Array.isArray(unavail[false])) {
            return unavail[false].includes(col.start);
        }
        return Boolean(col.isWeekend);
    }

    _assembleMatrix({ matrix, sectionField, rowFields, columns, carryOverRows }) {
        const colIdxByKey = new Map(columns.map((c, idx) => [c.key, idx]));
        const sectionMap = new Map();

        const getOrCreateSection = (secInfo) => {
            const secKey = secInfo ? `${secInfo.field}:${secInfo.token}` : "__root__";
            if (!sectionMap.has(secKey)) {
                sectionMap.set(secKey, {
                    key: secKey,
                    isSection: Boolean(secInfo),
                    sectionInfo: secInfo,
                    sectionField,
                    rowMap: new Map(),
                    rows: [],
                    colTotals: new Array(columns.length).fill(0),
                    total: 0,
                });
            }
            return sectionMap.get(secKey);
        };

        const ensureRow = (sec, rowParts, isCarryOver = false) => {
            const rowKey = rowParts.map((p) => `${p.field}:${p.token}`).join("|") || "__all__";
            if (!sec.rowMap.has(rowKey)) {
                const domain = [];
                if (sec.sectionInfo) {
                    domain.push([sec.sectionInfo.field, "=", sec.sectionInfo.value]);
                }
                for (const p of rowParts) {
                    domain.push([p.field, "=", p.value]);
                }
                const rowObj = {
                    key: `${sec.key}::${rowKey}`,
                    rowKey,
                    sectionKey: sec.key,
                    sectionResId: sec.sectionInfo ? sec.sectionInfo.res_id : false,
                    parts: rowParts,
                    rowFieldSpecs: rowFields,
                    domain,
                    cells: columns.map((c) => ({
                        colKey: c.key,
                        value: 0,
                        count: 0,
                        readonly: false,
                    })),
                    total: 0,
                    isCarryOver,
                };
                sec.rowMap.set(rowKey, rowObj);
            } else if (!isCarryOver) {
                sec.rowMap.get(rowKey).isCarryOver = false;
            }
            return sec.rowMap.get(rowKey);
        };

        const entries = (matrix && matrix.entries) || [];
        let hasRecords = false;
        for (const entry of entries) {
            const sec = getOrCreateSection(entry.section);
            const row = ensureRow(sec, entry.rows || [], false);
            const cIdx = colIdxByKey.get(entry.col_key);
            if (cIdx !== undefined) {
                const cell = row.cells[cIdx];
                cell.value = Math.round((cell.value + Number(entry.value || 0)) * 10000) / 10000;
                cell.count += Number(entry.count || 0);
                cell.readonly = cell.readonly || Boolean(entry.readonly);
                hasRecords = true;
            }
        }

        // Merge carry-over rows (italic zero-hour rows from previous week / favorite tasks)
        for (const co of carryOverRows || []) {
            const sec = getOrCreateSection(co.section || null);
            ensureRow(sec, co.rows || [], true);
        }

        const colTotals = new Array(columns.length).fill(0);
        let grandTotal = 0;

        const sections = Array.from(sectionMap.values()).sort((a, b) => {
            const la = (a.sectionInfo && a.sectionInfo.label) || "";
            const lb = (b.sectionInfo && b.sectionInfo.label) || "";
            return la.localeCompare(lb);
        });

        for (const sec of sections) {
            const rows = Array.from(sec.rowMap.values());
            for (const row of rows) {
                let rTot = 0;
                for (let i = 0; i < columns.length; i++) {
                    const v = row.cells[i].value;
                    rTot += v;
                    sec.colTotals[i] = Math.round((sec.colTotals[i] + v) * 10000) / 10000;
                    colTotals[i] = Math.round((colTotals[i] + v) * 10000) / 10000;
                }
                row.total = Math.round(rTot * 10000) / 10000;
                if (row.total > 0) {
                    row.isCarryOver = false;
                }
                sec.total = Math.round((sec.total + row.total) * 10000) / 10000;
            }
            // Sort non-carry-over rows first alphabetically, carry-over rows alphabetically below
            rows.sort((a, b) => {
                if (Boolean(a.isCarryOver) !== Boolean(b.isCarryOver)) {
                    return a.isCarryOver ? 1 : -1;
                }
                const la = a.parts.map((p) => p.label || "").join(" ");
                const lb = b.parts.map((p) => p.label || "").join(" ");
                return la.localeCompare(lb);
            });
            sec.rows = rows;
            delete sec.rowMap;
            grandTotal = Math.round((grandTotal + sec.total) * 10000) / 10000;
        }

        const maxColTotal = colTotals.reduce((acc, v) => Math.max(acc, Math.max(0, v)), 0);

        this.state.sections = sections;
        this.state.colTotals = colTotals;
        this.state.grandTotal = grandTotal;
        this.state.maxColTotal = maxColTotal;
        this.state.hasAnyRecords = hasRecords || sections.some((s) => s.rows.length > 0);
    }

    async setRange(rangeName, reloadParams) {
        if (this.state.activeRangeName === rangeName) {
            return;
        }
        this.state.activeRangeName = rangeName;
        try {
            window.localStorage.setItem(this._scaleStorageKey(), rangeName);
        } catch {
            // Ignore storage errors
        }
        await this.load({ ...reloadParams, keepAnchor: true });
    }

    async toggleWeekends(reloadParams) {
        this.state.showWeekends = !this.state.showWeekends;
        this._saveWeekendPref(this.state.showWeekends);
        await this.load({ ...reloadParams, keepAnchor: true });
    }

    async stepPeriod(direction, reloadParams) {
        const span = this.activeRange.span;
        if (span === "day") {
            this.state.anchor = addDaysIso(this.state.anchor, direction);
        } else if (span === "month") {
            this.state.anchor = addMonthsIso(this.state.anchor, direction);
        } else if (span === "year") {
            this.state.anchor = addYearsIso(this.state.anchor, direction);
        } else {
            this.state.anchor = addDaysIso(this.state.anchor, 7 * direction);
        }
        await this.load({ ...reloadParams, keepAnchor: true });
    }

    async goToday(reloadParams) {
        this.state.anchor = isoToday();
        await this.load({ ...reloadParams, keepAnchor: true });
    }

    getCellDomain(row, colIndex) {
        const col = this.state.columns[colIndex];
        const colField = this.archInfo.colField.name;
        return [
            ...(this.state.domain || []),
            ...row.domain,
            [colField, ">=", col.start],
            [colField, "<=", col.end],
        ];
    }

    async updateCell(row, colIndex, newValue) {
        const cell = row.cells[colIndex];
        const oldValue = Number(cell.value || 0);
        const delta = Math.round((Number(newValue) - oldValue) * 10000) / 10000;
        if (Math.abs(delta) < 1e-6) {
            return { changed: false };
        }
        const cellDomain = this.getCellDomain(row, colIndex);
        const res = await this.orm.call(
            this.resModel,
            "grid_update_cell",
            [cellDomain, this.archInfo.measureField, delta],
            { context: this.state.context }
        );
        return { changed: true, result: res };
    }
}
