// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { onWillStart, proxy, t, useProps } from "@odoo/owl";
import { AvatarCard } from "@mail/core/web/avatar_card/avatar_card";
import { browser } from "@web/core/browser/browser";
import { ConfirmationDialog, deleteConfirmationMessage } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Domain } from "@web/core/domain";
import { deserializeDate, deserializeDateTime, serializeDateTime } from "@web/core/l10n/dates";
import { localization } from "@web/core/l10n/localization";
import { is24HourFormat } from "@web/core/l10n/time";
import { _t } from "@web/core/l10n/translation";
import { usePopover } from "@web/core/popover/popover_hook";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { imageUrl } from "@web/core/utils/urls";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";
import { timelineView } from "@web_gantt/timeline_view";
import { TimelineController } from "@web_gantt/timeline_controller";
import { TimelineEditor, TimelineRecordDialog } from "@web_gantt/timeline_editor";
import { formatHours, rowHeightFor, stackPills } from "@web_gantt/timeline_layout";
import { TimelineModel } from "@web_gantt/timeline_model";
import { POPOVER_DELAY, TimelinePopover } from "@web_gantt/timeline_popover";
import { TimelineRenderer } from "@web_gantt/timeline_renderer";
import { TimelineSidePanel } from "@web_gantt/timeline_side_panel";
import { askRecurrenceScope } from "../../dialogs/recurrence_scope_dialog";

const { DateTime } = luxon;
const SPLIT_EDGE_PX = 8;

function startOfWeekLocal(day) {
    const d = day.startOf("day");
    return d.minus({ days: (d.weekday + 7 - (localization.weekStart || 7)) % 7 });
}

function singlePeriodRange(kind, focus) {
    const day = focus.startOf("day");
    if (kind === "day") {
        return { kind, start: day, stop: day, focus: day };
    }
    if (kind === "week") {
        const start = startOfWeekLocal(day);
        return { kind, start, stop: start.plus({ days: 6 }), focus: day };
    }
    if (kind === "month") {
        const start = day.startOf("month");
        return { kind, start, stop: start.endOf("month").startOf("day"), focus: day };
    }
    if (kind === "quarter") {
        const qMonth = Math.floor((day.month - 1) / 3) * 3 + 1;
        const start = day.set({ month: qMonth, day: 1 }).startOf("day");
        return { kind, start, stop: start.plus({ months: 3 }).minus({ days: 1 }), focus: day };
    }
    if (kind === "year") {
        const start = day.startOf("year");
        return { kind, start, stop: start.endOf("year").startOf("day"), focus: day };
    }
    return null;
}

function planningPanelTitle(count) {
    if (count === null || count === undefined) {
        return "";
    }
    return count ? _t("%s to schedule", count) : _t("Nothing to schedule");
}

function formatShortTime(dt) {
    if (!dt || !dt.isValid) {
        return "";
    }
    if (is24HourFormat()) {
        return dt.toFormat("HH:mm");
    }
    return dt.toFormat("h:mm a");
}

function formatCompactHours(hours) {
    const rounded = Math.round((hours || 0) * 60);
    if (rounded <= 0) {
        return "0h";
    }
    const h = Math.floor(rounded / 60);
    const m = rounded % 60;
    if (!m) {
        return `${h}h`;
    }
    return `${h}h ${m}m`;
}

export class PlanningSidePanel extends TimelineSidePanel {
    get title() {
        return planningPanelTitle(this.props.model.panel.count);
    }
}

export class PlanningGanttPopover extends TimelinePopover {
    static template = "planning.PlanningGanttPopover";

    setup() {
        super.setup();
        this.dialog = useService("dialog");
        this.orm = useService("orm");
    }

    get canUnschedule() {
        return (
            this.canEdit &&
            Boolean(this.props.record?.start) &&
            Boolean(this.props.record?.stop)
        );
    }

    get canDelete() {
        return this.canEdit && this.props.archInfo.canDelete;
    }

    async onUnscheduleClick() {
        const resId = this.props.record.resId;
        this.props.close();
        await this.props.editor?.unscheduleRecord({ resId });
    }

    async onDeleteClick() {
        const record = this.props.record;
        this.props.close();
        await this.props.editor?.deleteSlotWithRecurrence(record);
    }
}

export class CompleteGanttModel extends TimelineModel {
    setup(params) {
        super.setup(params);
        this._resourcesInfo = {};
        this._durationBasedDays = {};
        // Start side panel collapsed on fresh load until explicitly toggled open (01, 02, 19)
        this.panel.open = browser.localStorage.getItem(this._panelKey) === "true";
    }

    _firstRange(context) {
        const searchParams = new URLSearchParams(browser.location.search || "");
        const qsStart = searchParams.get("date_start") || context.default_start_date;
        const qsStop = searchParams.get("date_end") || context.default_stop_date;
        if (qsStart && qsStop) {
            const parseDay = (val) => {
                if (DateTime.isDateTime(val)) {
                    return val.startOf("day");
                }
                const str = String(val).slice(0, 10);
                const parsed = deserializeDate(str);
                return parsed && parsed.isValid ? parsed.startOf("day") : null;
            };
            const start = parseDay(qsStart);
            const stop = parseDay(qsStop);
            if (start && stop && stop >= start) {
                return { kind: "custom", start, stop, focus: start };
            }
        }
        const base = super._firstRange(context);
        if (base && base.kind !== "custom") {
            return singlePeriodRange(base.kind, base.focus) || base;
        }
        return base;
    }

    async setKind(kind, focus) {
        this._dropPendingStep();
        const targetFocus = (focus || this._focusForKind(kind)).startOf("day");
        const range = singlePeriodRange(kind, targetFocus);
        if (range) {
            await this._reload({ range });
            this.notify();
            return;
        }
        return super.setKind(kind, focus);
    }

    async goToday() {
        this._dropPendingStep();
        const today = DateTime.now().startOf("day");
        if (this.period && today >= this.period.start && today < this.period.stop) {
            this.range = { ...this.range, focus: today };
            this._focusVersion++;
            this._publish();
            this.notify();
            return "scrolled";
        }
        if (this.range && this.range.kind !== "custom") {
            const range = singlePeriodRange(this.range.kind, today);
            if (range) {
                await this._reload({ range });
                this.notify();
                return "reloaded";
            }
        }
        return super.goToday();
    }

    _readSpecification() {
        const spec = super._readSpecification();
        spec.display_name = {};
        spec.recurrency_id = { fields: { display_name: {} } };
        spec.repeat = {};
        spec.allocated_percentage = {};
        spec.can_edit = {};
        spec.role_id = { fields: { display_name: {} } };
        spec.name = {};
        return spec;
    }

    _commit(request, result) {
        this._resourcesInfo = result.resources_info || {};
        this._durationBasedDays = result.duration_based_days || {};
        super._commit(request, result);
    }

    _publish() {
        super._publish();
        this._data.resourcesInfo = this._resourcesInfo || {};
        this._data.durationBasedDays = this._durationBasedDays || {};
    }
}

export class CompleteGanttEditor extends TimelineEditor {
    async _isRecurrentSlot(resId, record = null) {
        const rec = record || this.model.data.recordsById.get(resId);
        if (rec?.raw && ("recurrency_id" in rec.raw || "repeat" in rec.raw)) {
            return Boolean(rec.raw.recurrency_id || rec.raw.repeat);
        }
        try {
            const rows = await this.services.orm.read(
                this.model.resModel,
                [resId],
                ["recurrency_id"],
                { context: this.model.context }
            );
            return Boolean(rows?.[0]?.recurrency_id);
        } catch {
            return false;
        }
    }

    createFor({ period, row = null }) {
        let effPeriod = period;
        if (
            effPeriod?.start &&
            effPeriod?.stop &&
            effPeriod.start.hour === 0 &&
            effPeriod.start.minute === 0 &&
            Math.round(effPeriod.stop.diff(effPeriod.start, "hours").hours) === 24
        ) {
            const day = effPeriod.start.startOf("day");
            effPeriod = {
                start: day.set({ hour: 8, minute: 0, second: 0, millisecond: 0 }),
                stop: day.set({ hour: 16, minute: 0, second: 0, millisecond: 0 }),
            };
        }
        const context = this.creationContextFor({ period: effPeriod, row });
        const { onCreate, formViewId } = this.archInfo;
        const { dialog, action } = this.services;
        return new Promise((resolve, reject) => {
            const closed = async () => {
                try {
                    if (!this.model.disposed) {
                        await this.model.reload();
                    }
                    resolve();
                } catch (error) {
                    reject(error);
                }
            };
            if (onCreate) {
                Promise.resolve(
                    action.doAction(onCreate, { additionalContext: context, onClose: closed })
                ).catch(reject);
            } else {
                dialog.add(
                    FormViewDialog,
                    {
                        title: _t("Add Shift"),
                        resModel: this.model.resModel,
                        viewId: formViewId,
                        context,
                    },
                    { onClose: closed }
                );
            }
        });
    }

    async openRecord(resId) {
        if (this._recordOpen) {
            return;
        }
        this._recordOpen = true;
        try {
            await this.model.whenWritesDone();
        } catch (error) {
            this._recordOpen = false;
            throw error;
        }
        const { model, archInfo, services } = this;
        const { dialog } = services;
        const { canEdit, canDelete, formViewId } = archInfo;
        const rec = model.data.recordsById.get(resId);
        const panelRec = (model.panel?.records || []).find((r) => r.id === resId);
        const title = rec?.displayName || panelRec?.display_name || _t("Shift");
        const removeRecord = async () => {
            return Boolean(await this.deleteSlotWithRecurrence(rec || { resId }));
        };
        return new Promise((resolve, reject) => {
            try {
                dialog.add(
                    TimelineRecordDialog,
                    {
                        title,
                        resModel: model.resModel,
                        resId,
                        viewId: formViewId,
                        context: model.context,
                        readonly: !canEdit,
                        preventEdit: !canEdit,
                        removeRecord: canEdit && canDelete ? removeRecord : undefined,
                    },
                    {
                        onClose: async () => {
                            this._recordOpen = false;
                            try {
                                if (!model.disposed) {
                                    await model.reload();
                                }
                                resolve();
                            } catch (error) {
                                reject(error);
                            }
                        },
                    }
                );
            } catch (error) {
                this._recordOpen = false;
                reject(error);
            }
        });
    }

    async applyChange({ kind, resId, values, undo }) {
        if (kind === "move" || kind === "resize") {
            const isRecurrent = await this._isRecurrentSlot(resId);
            if (isRecurrent) {
                const scope = await askRecurrenceScope(this.services.dialog, {
                    title: _t("Edit Recurrent Shift"),
                    body: _t("How would you like to apply this change to the recurring shift series?"),
                    confirmLabel: _t("Confirm"),
                    confirmClass: "btn-primary",
                });
                if (!scope) {
                    return false;
                }
                return this._queueChange({
                    send: () =>
                        this.services.orm.call(
                            this.model.resModel,
                            "action_address_recurrency",
                            [[resId], scope, values],
                            { context: this.model.context }
                        ),
                    reloadOnRefusal: true,
                    announce: () =>
                        this._notifyChange({
                            message: _t("Recurrent shifts updated"),
                            plain: true,
                        }),
                });
            }
        }
        return super.applyChange({ kind, resId, values, undo });
    }

    async deleteSlotWithRecurrence(record) {
        const resId = record.resId;
        const { model, services } = this;
        const isRecurrent = await this._isRecurrentSlot(resId, record);
        if (isRecurrent) {
            const scope = await askRecurrenceScope(services.dialog, {
                title: _t("Delete Recurrent Shift"),
                body: _t("Choose which recurring shifts you want to delete."),
                confirmLabel: _t("Delete"),
                confirmClass: "btn-danger",
            });
            if (!scope) {
                return false;
            }
            await this._queueChange({
                send: () =>
                    services.orm.call(model.resModel, "action_unlink", [[resId], scope], {
                        context: model.context,
                    }),
                immediate: true,
            });
            return true;
        }
        return new Promise((resolve) => {
            services.dialog.add(
                ConfirmationDialog,
                {
                    title: _t("Bye-bye, record!"),
                    body: deleteConfirmationMessage,
                    confirmLabel: _t("Delete"),
                    confirmClass: "btn-danger",
                    cancelLabel: _t("No, keep it"),
                    cancel: () => resolve(false),
                    confirm: async () => {
                        await this._queueChange({
                            send: () =>
                                services.orm.call(model.resModel, "action_unlink", [[resId], "this"], {
                                    context: model.context,
                                }),
                            immediate: true,
                        });
                        resolve(true);
                    },
                },
                { onClose: () => resolve(false) }
            );
        });
    }

    scheduleRecord({ resId, values }) {
        const { model, services } = this;
        const startStr = values.start_datetime;
        const stopStr = values.end_datetime;
        const extra = { ...values };
        delete extra.start_datetime;
        delete extra.end_datetime;
        return this._queueChange({
            send: () =>
                services.orm.call(
                    model.resModel,
                    "assign_slot",
                    [resId, startStr, stopStr, extra],
                    { context: model.context }
                ),
            reloadOnRefusal: true,
            announce: (result) => {
                if (!result?.ok) {
                    return;
                }
                const message = result.partial
                    ? _t("Shift partially scheduled")
                    : _t("Shift scheduled");
                this._showCustomUndoToast(message, async () => {
                    await services.orm.call(
                        model.resModel,
                        "undo_assign_slot",
                        [result.undo],
                        { context: model.context }
                    );
                    if (!model.disposed) {
                        await model.reload();
                    }
                });
            },
        });
    }

    unscheduleRecord({ resId }) {
        const { model, services } = this;
        return this._queueChange({
            send: () =>
                services.orm.call(model.resModel, "action_unschedule", [[resId]], {
                    context: model.context,
                }),
            reloadOnRefusal: true,
            immediate: true,
        });
    }

    splitPill(record, splitIso) {
        const { model, services } = this;
        return this._queueChange({
            send: () =>
                services.orm.call(model.resModel, "split_pill", [[record.resId], splitIso], {
                    context: model.context,
                }),
            reloadOnRefusal: true,
            announce: (result) => {
                if (!result?.orig_id) {
                    return;
                }
                this._showCustomUndoToast(_t("Shift divided into two"), async () => {
                    await services.orm.call(
                        model.resModel,
                        "undo_split_shift",
                        [result.orig_id, result.new_id, result.orig_vals],
                        { context: model.context }
                    );
                    if (!model.disposed) {
                        await model.reload();
                    }
                });
            },
        });
    }

    _showCustomUndoToast(message, undoCallback) {
        this.closeNotification();
        if (this.model.disposed) {
            return;
        }
        const handle = {};
        let clicked = false;
        handle.close = this.services.notification.add(message, {
            type: "success",
            sticky: false,
            buttons: [
                {
                    name: _t("Undo"),
                    icon: "undo",
                    onClick: async () => {
                        if (clicked) {
                            return;
                        }
                        clicked = true;
                        handle.close?.();
                        await undoCallback();
                    },
                },
            ],
        });
        this._current = handle;
    }
}

export class CompleteGanttRenderer extends TimelineRenderer {
    static template = "planning.PlanningGanttRenderer";
    static components = {
        ...TimelineRenderer.components,
        PlanningSidePanel,
    };
    props = useProps({
        model: t.object(),
        archInfo: t.object(),
        editor: t.object().optional(),
        noContentHelp: t.string().optional(),
        selection: t.object().optional(),
        dependencies: t.object().optional(),
        isManager: t.boolean().optional(),
        onDragModeChange: t.function().optional(),
        highlightedIds: t.any().optional(),
    });

    get rowLeadTemplate() {
        return "planning.PlanningRowLead";
    }

    setup() {
        super.setup();
        this.splitState = proxy({ target: null });
        this.popover = usePopover(PlanningGanttPopover, {
            position: "bottom",
            onPositioned: (element, { direction }) => {
                const shift = { bottom: 1, top: -1 }[direction];
                if (shift) {
                    element.style.top = `${parseFloat(element.style.top) + shift}px`;
                }
            },
            closeOnClickAway: (target) => !this._isPopoverAnchor(target),
            onClose: () => {
                if (this._popoverFor !== null) {
                    this._lockClicks(250, false);
                }
                this._popoverFor = null;
            },
        });
        this.avatarCard = usePopover(AvatarCard, {
            position: "right",
        });
    }

    _holdDrag(mode) {
        super._holdDrag(mode);
        this.splitState.target = null;
        this.props.onDragModeChange?.(mode);
    }

    _buildFold(data, unavailable, offset, minWidth) {
        const effMin = data.scaleId === "week" && data.columns.length <= 7 ? 140 : minWidth;
        return super._buildFold(data, unavailable, offset, effMin);
    }

    resourceAvatarUrl(info) {
        if (!info?.id) {
            return "";
        }
        return imageUrl("resource.resource", info.id, "avatar_128");
    }

    onOpenResourceCard(ev, info) {
        if (!info?.id) {
            return;
        }
        if (info.resource_type === "material" && (info.role_count || 0) <= 1) {
            return;
        }
        if (this.avatarCard.isOpen) {
            this.avatarCard.close();
        }
        this.avatarCard.open(ev.currentTarget, {
            id: info.id,
            model: "resource.resource",
        });
    }

    splitTargetForRow(rowId) {
        return this.splitState.target?.rowId === rowId ? this.splitState.target : null;
    }

    onPillLeave(pill, row, ev) {
        super.onPillLeave(pill, row, ev);
        if (this.splitState.target?.pillId === pill.id) {
            this.splitState.target = null;
        }
    }

    onPillPointerMove(ev, pill, row) {
        if (
            !this.props.isManager ||
            this._dragMode ||
            ev.pointerType === "touch" ||
            this.data.isSample ||
            this.data.scaleId === "day"
        ) {
            if (this.splitState.target) {
                this.splitState.target = null;
            }
            return;
        }
        const pillEl = ev.currentTarget;
        const rowEl = pillEl.closest(".o_tl_row");
        const pillsLayer = pillEl.closest(".o_tl_pills");
        if (!rowEl || !pillsLayer) {
            return;
        }
        const pillRect = pillEl.getBoundingClientRect();
        const layerRect = pillsLayer.getBoundingClientRect();
        const colHeaders = [...this.rendererRef().querySelectorAll(".o_tl_col[data-index]")].filter(
            (el) => !el.classList.contains("o_tl_folded")
        );
        let best = null;
        let bestDist = Infinity;
        for (const header of colHeaders) {
            const idx = Number(header.dataset.index);
            const col = this.data.columns[idx];
            if (!col) {
                continue;
            }
            const rect = header.getBoundingClientRect();
            const borderX = this._isRtl() ? rect.right : rect.left;
            if (borderX <= pillRect.left + 2 || borderX >= pillRect.right - 2) {
                continue;
            }
            const dist = Math.abs(ev.clientX - borderX);
            if (dist <= SPLIT_EDGE_PX && dist < bestDist) {
                bestDist = dist;
                best = { borderX, splitDt: col.start };
            }
        }
        if (!best) {
            if (this.splitState.target?.pillId === pill.id) {
                this.splitState.target = null;
            }
            return;
        }
        const leftPx = best.borderX - layerRect.left;
        const topPx = pill.top;
        this.splitState.target = {
            pillId: pill.id,
            rowId: row.row.id,
            splitIso: serializeDateTime(best.splitDt),
            style: `left: ${leftPx}px; top: ${topPx}px; height: 23px;`,
        };
    }

    onPillClick(ev, pill, row, element = null) {
        const target = this.splitState.target;
        if (target && target.pillId === pill.id && target.rowId === row.row.id) {
            ev.stopPropagation();
            this._cancelPopover();
            this.popover.close();
            this.splitState.target = null;
            this.props.editor?.splitPill(pill.record, target.splitIso);
            return;
        }
        super.onPillClick(ev, pill, row, element);
    }

    _progressOf(row, data) {
        const entry =
            row.fieldName && row.resId !== null && row.resId !== undefined
                ? data.progress[row.fieldName]?.[row.resId]
                : null;
        return this._formatProgressEntry(entry);
    }

    _formatProgressEntry(entry) {
        if (!entry) {
            return null;
        }
        const value = Number(entry.value) || 0;
        const maximum = Number(entry.max_value) || 0;
        if (entry.is_fully_flexible || maximum <= 0) {
            if (value <= 0 && !entry.warning) {
                return null;
            }
            return {
                label: formatCompactHours(value),
                over: false,
                hasBar: false,
                fill: 0,
                tooltip: formatCompactHours(value),
                warning: entry.warning || null,
            };
        }
        const remaining = maximum - value;
        const pct = Math.round((value / maximum) * 100);
        return {
            label: remaining >= 0 ? formatCompactHours(remaining) : `-${formatCompactHours(-remaining)}`,
            over: value > maximum,
            hasBar: true,
            fill: Math.min(value / maximum, 1) * 100,
            tooltip: `${formatHours(value)} / ${formatHours(maximum)} (${pct}%)`,
            warning: null,
        };
    }

    _dailyHoursForRecords(records, data) {
        const colHours = new Array(data.columns.length).fill(0);
        for (const rec of records) {
            if (!rec?.start || !rec?.stop) {
                continue;
            }
            const totalMs = Math.max(1, rec.stop.toMillis() - rec.start.toMillis());
            const alloc = Number(rec.allocatedHours) || 0;
            if (alloc <= 0) {
                continue;
            }
            for (let idx = 0; idx < data.columns.length; idx++) {
                const col = data.columns[idx];
                const ovStart = Math.max(rec.start.toMillis(), col.start.toMillis());
                const ovStop = Math.min(rec.stop.toMillis(), col.stop.toMillis());
                if (ovStop > ovStart) {
                    colHours[idx] += alloc * ((ovStop - ovStart) / totalMs);
                }
            }
        }
        return colHours;
    }

    _buildTotal(data, fold) {
        const height = rowHeightFor(1);
        const colHours = this._dailyHoursForRecords(data.records, data);
        const maxHrs = Math.max(...colHours, 0);
        const bars = [];
        for (let idx = 0; idx < data.columns.length; idx++) {
            const hrs = colHours[idx];
            if (hrs <= 0 || fold.foldedRun(idx)) {
                continue;
            }
            const ratio = maxHrs > 0 ? Math.max(0.28, hrs / maxHrs) : 0.28;
            const barHeight = Math.round(height * 0.85 * ratio);
            bars.push({
                key: idx,
                count: formatCompactHours(hrs),
                style: `${this._spanStyle(idx * data.parts, (idx + 1) * data.parts, data)}; height: ${barHeight}px`,
            });
        }
        const firstProgressField = Object.keys(data.progress || {})[0];
        const totalEntry = firstProgressField ? data.progress[firstProgressField]?.__default : null;
        return {
            height,
            bars,
            cells: fold.plainCells,
            progress: this._formatProgressEntry(totalEntry),
        };
    }

    _buildRows(data, unavailable, fold) {
        const resInfoMap = data.resourcesInfo || {};
        return data.visibleRows.map((row) => {
            const cells = unavailable.has(row.id)
                ? fold.cellsFor(unavailable.get(row.id))
                : fold.plainCells;
            const progress = this._progressOf(row, data);
            const resourceInfo =
                row.fieldName === "resource_ids" && row.resId
                    ? resInfoMap[String(row.resId)] || null
                    : null;
            let resourceSubLabel = "";
            if (resourceInfo) {
                if (resourceInfo.resource_type === "user" && resourceInfo.job_title) {
                    resourceSubLabel = `(${resourceInfo.job_title})`;
                } else if (
                    resourceInfo.resource_type === "material" &&
                    resourceInfo.default_role_name
                ) {
                    resourceSubLabel = `(${resourceInfo.default_role_name})`;
                }
            }

            if (row.isGroup) {
                const rowRecords = row.recordIds
                    .map((id) => data.recordsById.get(id))
                    .filter(Boolean);
                const colHours = this._dailyHoursForRecords(rowRecords, data);
                const segments = [];
                const showOvertime = row.fieldName === "resource_ids" && row.resId;
                const entry = showOvertime ? data.progress.resource_ids?.[row.resId] : null;
                const dailyCap =
                    entry && entry.max_value > 0
                        ? entry.max_value / Math.max(1, data.columns.length)
                        : 0;
                for (let idx = 0; idx < data.columns.length; idx++) {
                    const hrs = colHours[idx];
                    if (hrs <= 0 || fold.foldedRun(idx)) {
                        continue;
                    }
                    let cls = "";
                    let text = formatCompactHours(hrs);
                    if (showOvertime && dailyCap > 0) {
                        const pct = Math.round((hrs / dailyCap) * 100);
                        if (pct > 100) {
                            cls = "o_planning_gp_danger";
                        } else if (pct < 80) {
                            cls = "o_planning_gp_warning";
                        } else {
                            cls = "o_planning_gp_success";
                        }
                        if (data.scaleId === "week") {
                            text = `${text} (${pct}%)`;
                        }
                    }
                    segments.push({
                        key: idx,
                        count: text,
                        className: cls,
                        style: this._spanStyle(idx * data.parts, (idx + 1) * data.parts, data),
                    });
                }
                return {
                    kind: "group",
                    key: row.id,
                    row,
                    resourceInfo,
                    resourceSubLabel,
                    height: 40,
                    cells,
                    progress,
                    pills: [],
                    counts: segments,
                };
            }

            const pills = stackPills(this._pillsOfRow(row, data));
            const lines = pills.reduce((most, pill) => Math.max(most, pill.line), 0);
            return {
                kind: "pills",
                key: row.id,
                row,
                resourceInfo,
                resourceSubLabel,
                height: rowHeightFor(lines),
                cells,
                progress,
                pills: pills.map((pill) => this.pillOf(pill.record, pill.line)),
            };
        });
    }

    pillOf(record, line) {
        const desc = super.pillOf(record, line);
        const raw = record.raw || {};
        const groupBy = this.data.groupBy || [];
        const groupedByRole = groupBy.includes("role_id");
        const roleName =
            raw.role_id && typeof raw.role_id === "object"
                ? raw.role_id.display_name || ""
                : Array.isArray(raw.role_id)
                ? raw.role_id[1] || ""
                : "";
        const hasNote = Boolean(raw.name && String(raw.name).trim());
        const sameDay =
            record.start &&
            record.stop &&
            record.start.hasSame(record.stop.minus({ seconds: 1 }), "day");

        let label = "";
        if (sameDay) {
            const timePart = `${formatShortTime(record.start)} - ${formatShortTime(record.stop)}`;
            const pct = Number(raw.allocated_percentage ?? 100);
            const hrsPart =
                Math.abs(pct - 100) > 0.5 && Number(raw.allocated_hours) > 0
                    ? ` (${formatCompactHours(Number(raw.allocated_hours))})`
                    : "";
            const rolePart = !groupedByRole && roleName ? ` ${roleName}` : "";
            const notePart = hasNote ? " 💬" : "";
            label = `${timePart}${hrsPart}${rolePart}${notePart}`;
        } else {
            const parts = [];
            if (!groupedByRole && roleName) {
                parts.push(roleName);
            }
            if (hasNote) {
                parts.push("💬");
            }
            label = parts.join(" ");
        }
        desc.label = label;

        const highlighted = this.props.highlightedIds;
        if (highlighted && highlighted.size > 0 && !highlighted.has(record.id)) {
            desc.className = `${desc.className} o_planning_dimmed`;
        }
        // R2: duration-based days progress — draw the pill against the hours available on
        // the duration-based days it covers instead of the naive elapsed time.
        const durationProgress = this._durationBasedProgress(record);
        if (durationProgress !== null) {
            desc.progress = durationProgress;
        }
        return desc;
    }

    _durationBasedProgress(record) {
        const raw = record.raw || {};
        const daysByResource = this.data.durationBasedDays || {};
        const resIds = (Array.isArray(raw.resource_ids) ? raw.resource_ids : []).map((r) =>
            String(typeof r === "object" && r ? r.id : r)
        );
        if (!resIds.length || !record.start || !record.stop) {
            return null;
        }
        let available = 0;
        let covered = 0;
        for (const resId of resIds) {
            for (const entry of daysByResource[resId] || []) {
                const dayStart = deserializeDateTime(entry[0]);
                const dayStop = deserializeDateTime(entry[1]);
                if (!dayStart || !dayStart.isValid || !dayStop || !dayStop.isValid) {
                    continue;
                }
                const hours = Number(entry[2]) || 0;
                if (hours <= 0) {
                    continue;
                }
                const ovStart = Math.max(record.start.toMillis(), dayStart.toMillis());
                const ovStop = Math.min(record.stop.toMillis(), dayStop.toMillis());
                if (ovStop <= ovStart) {
                    continue;
                }
                available += hours;
                covered += ((ovStop - ovStart) / 3600000) * 1;
            }
        }
        if (available <= 0) {
            return null;
        }
        return Math.min(100, Math.round((covered / available) * 100));
    }
}

export class CompletePlanningGanttController extends TimelineController {
    static template = "planning.PlanningGanttController";

    setup() {
        super.setup();
        this.action = useService("action");
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.planningState = proxy({
            isManager: false,
            draggingMove: false,
            highlightedIds: null,
        });
        this.onDragModeChange = (mode) => {
            this.planningState.draggingMove = mode === "move";
        };
        onWillStart(async () => {
            this.planningState.isManager = await user.hasGroup("planning.group_planning_manager");
        });
    }

    get panelCountText() {
        const { open, count } = this.model.panel;
        return open ? "" : planningPanelTitle(count);
    }

    get showCopyPrevious() {
        return (
            this.planningState.isManager &&
            this.shownRange?.kind === "week" &&
            this.data.scaleId === "week"
        );
    }

    get showPrint() {
        return ["week", "month"].includes(this.shownRange?.kind);
    }

    _createForNew() {
        const renderer = this.selection.renderer;
        const block =
            renderer?.isMultiSelect && this.selection.state.cellCount ? renderer.firstBlock() : null;
        if (block) {
            return this.editor.createFor({
                period: renderer.partPeriod(block.fromPart, block.toPart),
                row: renderer.rowOf(block.rowId).row,
            });
        }
        const today = DateTime.now().startOf("day");
        const period = this.data.period;
        const focusDay =
            period && today >= period.start && today < period.stop
                ? today
                : (this.model.range?.start || today).startOf("day");
        return this.editor.createFor({
            period: {
                start: focusDay.set({ hour: 8, minute: 0, second: 0, millisecond: 0 }),
                stop: focusDay.set({ hour: 16, minute: 0, second: 0, millisecond: 0 }),
            },
        });
    }

    async onPublish() {
        const period = this.data.period;
        if (!period?.start || !period?.stop) {
            return;
        }
        const endInclusive = period.stop.minus({ seconds: 1 });
        await this.action.doAction("planning.planning_send_action", {
            additionalContext: {
                default_start_datetime: serializeDateTime(period.start),
                default_end_datetime: serializeDateTime(endInclusive),
                planning_send_domain: this.model.domain,
            },
            onClose: () => {
                if (!this.model.disposed) {
                    this.model.reload();
                }
            },
        });
    }

    async onCopyPreviousWeek() {
        const start = this.data.period?.start;
        if (!start) {
            return;
        }
        const [copiedIds, originalIds] = await this.orm.call(
            this.props.resModel,
            "action_copy_previous_week",
            [serializeDateTime(start), this.model.domain],
            { context: this.model.context }
        );
        if (!copiedIds?.length) {
            this.notification.add(
                _t("There are no shifts to copy from the previous week, or they were already copied."),
                { type: "warning" }
            );
            return;
        }
        this.planningState.highlightedIds = new Set(copiedIds);
        await this.model.reload();
        let undone = false;
        const close = this.notification.add(
            _t("Previous week's shifts copied (%s).", copiedIds.length),
            {
                type: "success",
                sticky: true,
                buttons: [
                    {
                        name: _t("Undo"),
                        icon: "undo",
                        onClick: async () => {
                            if (undone) {
                                return;
                            }
                            undone = true;
                            close();
                            this.planningState.highlightedIds = null;
                            await this.orm.call(
                                this.props.resModel,
                                "action_rollback_copy_previous_week",
                                [copiedIds, originalIds],
                                { context: this.model.context }
                            );
                            if (!this.model.disposed) {
                                await this.model.reload();
                            }
                        },
                    },
                ],
                onClose: () => {
                    this.planningState.highlightedIds = null;
                },
            }
        );
    }

    async onAutoPlan() {
        const period = this.data.period;
        const periodDomain = period
            ? [
                  ["start_datetime", "<", serializeDateTime(period.stop)],
                  ["end_datetime", ">", serializeDateTime(period.start)],
              ]
            : [];
        const fullDomain = Domain.and([this.model.domain, periodDomain]).toList();
        const result = await this.orm.call(
            this.props.resModel,
            "auto_plan_ids",
            [fullDomain],
            { context: this.model.context }
        );
        const assignedIds = result?.assigned_ids || [];
        if (!assignedIds.length) {
            this.notification.add(
                _t("No open shifts could be automatically assigned in this period."),
                { type: "warning" }
            );
            return;
        }
        this.planningState.highlightedIds = new Set(assignedIds);
        await this.model.reload();
        let undone = false;
        const close = this.notification.add(
            _t("%s shift(s) automatically planned.", assignedIds.length),
            {
                type: "success",
                sticky: true,
                buttons: [
                    {
                        name: _t("Undo"),
                        icon: "undo",
                        onClick: async () => {
                            if (undone) {
                                return;
                            }
                            undone = true;
                            close();
                            this.planningState.highlightedIds = null;
                            await this.orm.call(
                                this.props.resModel,
                                "action_rollback_auto_plan_ids",
                                [result.rollback_map],
                                { context: this.model.context }
                            );
                            if (!this.model.disposed) {
                                await this.model.reload();
                            }
                        },
                    },
                ],
                onClose: () => {
                    this.planningState.highlightedIds = null;
                },
            }
        );
    }

    async onPrint() {
        const period = this.data.period;
        if (!period?.start || !period?.stop) {
            return;
        }
        const action = await this.orm.call(
            this.props.resModel,
            "action_print_plannings",
            [
                serializeDateTime(period.start),
                serializeDateTime(period.stop.minus({ seconds: 1 })),
                this.model.groupBy,
                this.model.domain,
            ],
            { context: this.model.context }
        );
        if (action) {
            await this.action.doAction(action);
        }
    }
}

registry.category("views").add("planning_gantt", {
    ...timelineView,
    Controller: CompletePlanningGanttController,
    Model: CompleteGanttModel,
    Renderer: CompleteGanttRenderer,
    Editor: CompleteGanttEditor,
});
