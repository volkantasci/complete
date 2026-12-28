// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import {
    Component,
    onMounted,
    onPatched,
    onWillDestroy,
    proxy,
    signal,
    t,
    useProps,
} from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { getGridMeasureSpec } from "./grid_components";

export class GridRenderer extends Component {
    static template = "web_grid.GridRenderer";
    props = useProps({
        model: t.object(),
        archInfo: t.object(),
        isMobile: t.boolean(),
        formatValue: t.function(),
        parseValue: t.function(),
        getCellMeta: t.function().optional(),
        getSectionMeta: t.function().optional(),
        getRowOvertimeProps: t.function().optional(),
        getColumnTotalMeta: t.function().optional(),
        getGrandTotalMeta: t.function().optional(),
        canInlineCreateSection: t.function().optional(),
        onStepPeriod: t.function(),
        onGoToday: t.function(),
        onSelectRange: t.function(),
        onToggleWeekends: t.function(),
        onCommitCell: t.function(),
        onDrilldownCell: t.function(),
        onInlineAddLine: t.function(),
        onRowPartClick: t.function(),
        onSectionAvatarClick: t.function().optional(),
    });

    setup() {
        this.notification = useService("notification");
        this.scrollWrapRef = signal.ref();
        this.editInputRef = signal.ref();

        this.state = proxy({
            scaleMenuOpen: false,
            hoveredRowKey: null,
            hoveredCellKey: null,
            editing: null, // { sectionIdx, rowIdx, colIdx, key, draft, invalid }
        });

        this._lastAutoScrollKey = null;
        this._navigatingEdit = false;
        this._onDocClick = () => {
            if (this.state.scaleMenuOpen) {
                this.state.scaleMenuOpen = false;
            }
        };

        onMounted(() => {
            document.addEventListener("click", this._onDocClick);
            this._maybeCenterToday();
        });

        onPatched(() => {
            this._maybeCenterToday();
            const inp = this.editInputRef();
            if (inp && document.activeElement !== inp) {
                inp.focus();
                inp.select();
            }
            if (this._navigatingEdit) {
                this._navigatingEdit = false;
            }
        });

        onWillDestroy(() => {
            document.removeEventListener("click", this._onDocClick);
        });
    }

    get modelState() {
        return this.props.model.state;
    }

    get activeRange() {
        return this.props.model.activeRange;
    }

    get canShowWeekendsOption() {
        return this.activeRange.step === "day";
    }

    get isEditableGrid() {
        return Boolean(
            this.props.archInfo.editable &&
                this.props.archInfo.edit &&
                !this.props.archInfo.measureReadonly &&
                this.props.archInfo.measureOperator === "sum" &&
                this.props.archInfo.measureField !== "__count"
        );
    }

    get showEmptyMatrix() {
        return (
            !this.modelState.hasAnyRecords &&
            !this.props.archInfo.displayEmpty &&
            !this.modelState.loading
        );
    }

    get gridStyle() {
        const cols = this.modelState.columns.length;
        const hideLineTotal = this.props.archInfo.hideLineTotal;
        if (this.props.isMobile) {
            const totalTrack = hideLineTotal ? "" : " minmax(84px, 88px)";
            return `grid-template-columns: minmax(216px, 1fr) repeat(${cols}, minmax(82px, 84px))${totalTrack};`;
        }
        const colTrack = cols > 7 ? "minmax(14ch, auto)" : "minmax(10ch, 1fr)";
        const totalTrack = hideLineTotal ? "" : " minmax(14ch, auto)";
        return `grid-template-columns: minmax(260px, auto) repeat(${cols}, ${colTrack})${totalTrack};`;
    }

    get measureWidgetSpec() {
        return getGridMeasureSpec(this.props.archInfo.measureWidget);
    }

    _maybeCenterToday() {
        if (this.props.isMobile) {
            return;
        }
        const cols = this.modelState.columns;
        const key = `${this.activeRange.name}:${this.modelState.startDate}:${cols.length}`;
        if (cols.length <= 7 || this._lastAutoScrollKey === key) {
            return;
        }
        const wrap = this.scrollWrapRef();
        if (!wrap) {
            return;
        }
        const todayEl = wrap.querySelector(".o_grid_col_header.o_grid_today");
        if (!todayEl) {
            return;
        }
        this._lastAutoScrollKey = key;
        window.requestAnimationFrame(() => {
            const wrapRect = wrap.getBoundingClientRect();
            const elRect = todayEl.getBoundingClientRect();
            const targetScroll =
                wrap.scrollLeft + (elRect.left - wrapRect.left) - wrapRect.width / 2 + elRect.width / 2;
            wrap.scrollLeft = Math.max(0, targetScroll);
        });
    }

    toggleScaleMenu(ev) {
        ev.stopPropagation();
        this.state.scaleMenuOpen = !this.state.scaleMenuOpen;
    }

    onPickRange(rangeName) {
        this.state.scaleMenuOpen = false;
        this.state.editing = null;
        this.props.onSelectRange(rangeName);
    }

    onToggleWeekendsClick(ev) {
        ev.stopPropagation();
        if (!this.canShowWeekendsOption) {
            return;
        }
        this.state.editing = null;
        this.props.onToggleWeekends();
    }

    cellKey(rowKey, colIdx) {
        return `${rowKey}::${colIdx}`;
    }

    isColUnavailable(col, sectionResId = false) {
        return this.props.model.isColumnUnavailable(col, sectionResId);
    }

    formatCellValue(val, opts = {}) {
        return this.props.formatValue(val, opts);
    }

    isCellReadonly(row, colIdx) {
        if (!this.isEditableGrid) {
            return true;
        }
        const cell = row.cells[colIdx];
        if (cell && cell.readonly) {
            return true;
        }
        if (this.props.getCellMeta) {
            const meta = this.props.getCellMeta(row, colIdx);
            if (meta && meta.readonly) {
                return true;
            }
        }
        return false;
    }

    isZeroValue(val) {
        return Math.abs(Number(val || 0)) < 1e-6;
    }

    getCellExtraClass(row, colIdx) {
        const cell = row.cells[colIdx];
        const classes = [];
        if (cell && Math.abs(cell.value) < 1e-6) {
            classes.push("o_grid_val_zero");
        }
        if (cell && cell.value < 0) {
            classes.push("text-danger");
        }
        if (this.props.getCellMeta) {
            const meta = this.props.getCellMeta(row, colIdx);
            if (meta && meta.className) {
                classes.push(meta.className);
            }
        }
        return classes.join(" ");
    }

    getSectionInfoMeta(section) {
        if (this.props.getSectionMeta) {
            return this.props.getSectionMeta(section) || {};
        }
        return {};
    }

    getColTotalInfo(colIdx) {
        if (this.props.getColumnTotalMeta) {
            return this.props.getColumnTotalMeta(colIdx) || {};
        }
        return {};
    }

    getGrandTotalInfo() {
        if (this.props.getGrandTotalMeta) {
            return this.props.getGrandTotalMeta() || {};
        }
        return {};
    }

    canShowInlineAdd(section) {
        if (!this.props.archInfo.createInline || !this.props.archInfo.create) {
            return false;
        }
        if (this.props.canInlineCreateSection) {
            return Boolean(this.props.canInlineCreateSection(section));
        }
        return true;
    }

    barHeightPercent(colIdx) {
        const maxVal = this.modelState.maxColTotal || 0;
        const val = Math.max(0, Number(this.modelState.colTotals[colIdx] || 0));
        if (maxVal <= 0 || val <= 0) {
            return 0;
        }
        return Math.max(8, Math.round((val / maxVal) * 100));
    }

    onCellMouseEnter(row, colIdx) {
        this.state.hoveredRowKey = row.key;
        this.state.hoveredCellKey = this.cellKey(row.key, colIdx);
    }

    onCellMouseLeave() {
        this.state.hoveredRowKey = null;
        this.state.hoveredCellKey = null;
    }

    onCellClick(sectionIdx, rowIdx, colIdx, row) {
        if (this.isCellReadonly(row, colIdx)) {
            return;
        }
        const key = this.cellKey(row.key, colIdx);
        if (this.state.editing && this.state.editing.key === key) {
            return;
        }
        const cell = row.cells[colIdx];
        const spec = this.measureWidgetSpec;
        if (spec && spec.isToggle && this.props.archInfo.measureWidget === "float_toggle") {
            const steps = spec.toggleSteps || [0, 0.5, 1];
            const cur = Number(cell.value || 0);
            const next = steps.find((s) => s > cur + 1e-6) ?? steps[0];
            this.props.onCommitCell(row, colIdx, next);
            return;
        }
        this.state.editing = {
            sectionIdx,
            rowIdx,
            colIdx,
            key,
            draft: this.formatCellValue(cell.value),
            invalid: false,
        };
    }

    onEditInput(ev) {
        if (!this.state.editing) {
            return;
        }
        this.state.editing.draft = ev.target.value;
        this.state.editing.invalid = false;
    }

    async _commitCurrentEdit({ move = null } = {}) {
        const ed = this.state.editing;
        if (!ed) {
            return;
        }
        const sec = this.modelState.sections[ed.sectionIdx];
        const row = sec && sec.rows[ed.rowIdx];
        if (!row) {
            this.state.editing = null;
            return;
        }

        let parsed;
        try {
            parsed = this.props.parseValue(ed.draft);
        } catch {
            ed.invalid = true;
            if (!move) {
                this.state.editing = null;
            }
            return;
        }
        if (typeof parsed !== "number" || !Number.isFinite(parsed)) {
            ed.invalid = true;
            if (!move) {
                this.state.editing = null;
            }
            return;
        }

        const oldVal = Number(row.cells[ed.colIdx].value || 0);
        if (move) {
            this._navigatingEdit = true;
        }
        this.state.editing = null;
        try {
            if (Math.abs(parsed - oldVal) >= 1e-6) {
                await this.props.onCommitCell(row, ed.colIdx, parsed);
            }
            if (move) {
                this._focusAdjacentCell(ed.sectionIdx, ed.rowIdx, ed.colIdx, move);
            }
        } finally {
            if (move) {
                window.requestAnimationFrame(() => {
                    this._navigatingEdit = false;
                });
            }
        }
    }

    _focusAdjacentCell(sectionIdx, rowIdx, colIdx, direction) {
        const flatRows = [];
        this.modelState.sections.forEach((sec, sIdx) => {
            sec.rows.forEach((r, rIdx) => {
                flatRows.push({ sIdx, rIdx, row: r });
            });
        });
        if (!flatRows.length) {
            return;
        }
        const colCount = this.modelState.columns.length;
        const curFlat = flatRows.findIndex((x) => x.sIdx === sectionIdx && x.rIdx === rowIdx);
        if (curFlat < 0) {
            return;
        }
        let nextFlat = curFlat;
        let nextCol = colIdx;
        const maxSteps = flatRows.length * colCount;

        for (let step = 0; step < maxSteps; step++) {
            if (direction === "down") {
                nextFlat += 1;
                if (nextFlat >= flatRows.length) {
                    nextFlat = 0;
                    nextCol = (nextCol + 1) % colCount;
                }
            } else if (direction === "right") {
                nextCol += 1;
                if (nextCol >= colCount) {
                    nextCol = 0;
                    nextFlat = (nextFlat + 1) % flatRows.length;
                }
            } else if (direction === "left") {
                nextCol -= 1;
                if (nextCol < 0) {
                    nextCol = colCount - 1;
                    nextFlat = (nextFlat - 1 + flatRows.length) % flatRows.length;
                }
            }

            const target = flatRows[nextFlat];
            if (target && !this.isCellReadonly(target.row, nextCol)) {
                this.onCellClick(target.sIdx, target.rIdx, nextCol, target.row);
                return;
            }
        }
    }

    onEditKeydown(ev) {
        if (ev.key === "Escape") {
            ev.preventDefault();
            this.state.editing = null;
        } else if (ev.key === "Enter") {
            ev.preventDefault();
            this._commitCurrentEdit({ move: "down" });
        } else if (ev.key === "Tab") {
            ev.preventDefault();
            this._commitCurrentEdit({ move: ev.shiftKey ? "left" : "right" });
        }
    }

    onEditBlur(_ev, cellKey) {
        if (this._navigatingEdit) {
            return;
        }
        if (this.state.editing && (!cellKey || this.state.editing.key === cellKey)) {
            this._commitCurrentEdit({ move: null });
        }
    }

    onDrilldownClick(ev, row, colIdx) {
        ev.stopPropagation();
        this.state.editing = null;
        this.props.onDrilldownCell(row, colIdx);
    }

    onAvatarClick(ev, section) {
        ev.stopPropagation();
        if (this.props.onSectionAvatarClick) {
            this.props.onSectionAvatarClick(ev.currentTarget, section);
        }
    }

    get emptyHelperTitle() {
        return _t("No records found for this period.");
    }
}
