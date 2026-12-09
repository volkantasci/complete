/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */
import { Component, onMounted, proxy, signal, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

const { DateTime } = luxon;

function formatDurationBadge(startMs, stopMs) {
    const minutes = Math.max(1, Math.floor((stopMs - startMs) / 60000));
    const hrs = Math.floor(minutes / 60);
    const mins = minutes % 60;
    return `${hrs}:${String(mins).padStart(2, "0")}`;
}

export class RoomBookingForm extends Component {
    static template = "room.RoomBookingForm";
    props = useProps({
        nowMs: t.number(),
        bookings: t.array(),
        editingBooking: t.any().optional(),
        submitting: t.boolean(),
        onSave: t.function(),
        onDiscard: t.function(),
    });

    gridRef = signal.ref();

    setup() {
        const editing = this.props.editingBooking || null;
        const today = DateTime.fromMillis(this.props.nowMs).startOf("day");
        const initialDay = editing
            ? DateTime.max(today, DateTime.fromMillis(editing.startMs).startOf("day"))
            : today;
        this.preservedStartMs = editing ? editing.startMs : null;
        this.state = proxy({
            title: editing ? editing.name : "",
            selectedDayIso: initialDay.toISODate(),
            startMs: editing ? editing.startMs : null,
            endMs: editing ? editing.stopMs : null,
        });

        onMounted(() => this.scrollToAnchor());
    }

    get nowDt() {
        return DateTime.fromMillis(this.props.nowMs);
    }

    get selectedDayDt() {
        return DateTime.fromISO(this.state.selectedDayIso).startOf("day");
    }

    get isEditing() {
        return Boolean(this.props.editingBooking);
    }

    get submitLabel() {
        return this.isEditing ? _t("Update Meeting") : _t("Add");
    }

    get canSubmit() {
        return (
            !this.props.submitting &&
            this.state.startMs !== null &&
            this.state.endMs !== null &&
            this.state.startMs < this.state.endMs
        );
    }

    get monthYearLabel() {
        return this.selectedDayDt.toFormat("MMMM yyyy");
    }

    get currentWeekMonday() {
        return this.nowDt.startOf("day").startOf("week");
    }

    get shownWeekMonday() {
        return this.selectedDayDt.startOf("week");
    }

    get canGoPrevWeek() {
        return this.shownWeekMonday.toMillis() > this.currentWeekMonday.toMillis();
    }

    get weekDays() {
        const todayMs = this.nowDt.startOf("day").toMillis();
        const activeIso = this.state.selectedDayIso;
        const monday = this.shownWeekMonday;
        const items = [];
        for (let offset = 0; offset < 7; offset++) {
            const day = monday.plus({ days: offset });
            const key = day.toISODate();
            items.push({
                key,
                dayNum: day.toFormat("d"),
                weekday: day.toFormat("ccc"),
                isPast: day.toMillis() < todayMs,
                isActive: key === activeIso,
            });
        }
        return items;
    }

    get _otherBookings() {
        const skipId = this.props.editingBooking?.id || null;
        return this.props.bookings
            .filter((item) => item.id !== skipId)
            .map((item) => ({
                startMs: item.startMs,
                stopMs: item.stopMs,
            }));
    }

    _isOccupied(ms, others) {
        return others.some((entry) => entry.startMs <= ms && ms < entry.stopMs);
    }

    _nextBlocker(ms, others, dayEndMs) {
        let earliest = dayEndMs;
        for (const entry of others) {
            if (entry.startMs > ms && entry.startMs < earliest) {
                earliest = entry.startMs;
            }
        }
        return earliest;
    }

    get timeSlots() {
        const now = this.nowDt;
        const day = this.selectedDayDt;
        const dayEnd = day.plus({ days: 1 });
        const dayEndMs = dayEnd.toMillis();
        const isToday = day.toISODate() === now.toISODate();
        const nowFloorMs = now.set({ second: 0, millisecond: 0 }).toMillis();
        const others = this._otherBookings;
        const editing = this.props.editingBooking;

        const { startMs, endMs } = this.state;
        const pointSet = new Set();
        const pinnedLiveStart =
            isToday &&
            !editing &&
            startMs !== null &&
            DateTime.fromMillis(startMs).toISODate() === this.state.selectedDayIso &&
            startMs <= nowFloorMs &&
            nowFloorMs - startMs < 30 * 60000;
        if (isToday && nowFloorMs < dayEndMs && !pinnedLiveStart) {
            pointSet.add(nowFloorMs);
        }
        for (let idx = 0; idx < 48; idx++) {
            const markMs = day.plus({ minutes: idx * 30 }).toMillis();
            if (!isToday || markMs > nowFloorMs) {
                pointSet.add(markMs);
            }
        }
        if (startMs !== null && DateTime.fromMillis(startMs).toISODate() === this.state.selectedDayIso) {
            pointSet.add(startMs);
        }
        if (endMs !== null && DateTime.fromMillis(endMs).toISODate() === this.state.selectedDayIso) {
            pointSet.add(endMs);
        }
        if (editing) {
            if (DateTime.fromMillis(editing.startMs).toISODate() === this.state.selectedDayIso) {
                pointSet.add(editing.startMs);
            }
            if (
                DateTime.fromMillis(editing.stopMs).toISODate() === this.state.selectedDayIso &&
                editing.stopMs > nowFloorMs
            ) {
                pointSet.add(editing.stopMs);
            }
        }

        const blockerMs = startMs !== null ? this._nextBlocker(startMs, others, dayEndMs) : null;
        if (startMs !== null && blockerMs === dayEndMs) {
            pointSet.add(dayEndMs);
        }

        const sorted = [...pointSet].sort((a, b) => a - b);
        return sorted.map((ms) => {
            const moment = DateTime.fromMillis(ms);
            const occupied = ms < dayEndMs ? this._isOccupied(ms, others) : true;
            let stateClass = "o_rm_slot_open";
            let clickable = !occupied;
            let durationText = "";

            if (startMs === null) {
                if (occupied) {
                    stateClass = "o_rm_slot_booked";
                    clickable = false;
                }
            } else {
                const canBeEnd = ms > startMs && ms <= blockerMs;
                if (ms === startMs) {
                    stateClass = "o_rm_slot_selected";
                    clickable = true;
                } else if (endMs !== null && ms > startMs && ms < endMs) {
                    stateClass = "o_rm_slot_selected";
                    clickable = true;
                } else if (endMs !== null && ms === endMs) {
                    stateClass = "o_rm_slot_end o_rm_slot_end_active";
                    clickable = true;
                    durationText = formatDurationBadge(startMs, ms);
                } else if (endMs === null && canBeEnd) {
                    stateClass = "o_rm_slot_end";
                    clickable = true;
                    durationText = formatDurationBadge(startMs, ms);
                } else if (occupied || ms === dayEndMs) {
                    stateClass = "o_rm_slot_booked";
                    clickable = false;
                }
            }

            return {
                ms,
                label: moment.toLocaleString(DateTime.TIME_SIMPLE),
                hour: moment.hour,
                stateClass,
                clickable,
                durationText,
                isEndBadge: Boolean(durationText),
            };
        });
    }

    scrollToAnchor() {
        const container = this.gridRef();
        if (!container) {
            return;
        }
        const targetMs = this.state.startMs;
        let anchorEl = null;
        if (targetMs !== null) {
            anchorEl = container.querySelector(`[data-slot-ms="${targetMs}"]`);
        }
        if (!anchorEl) {
            const eightAmMs = this.selectedDayDt.set({ hour: 8, minute: 0 }).toMillis();
            anchorEl = container.querySelector(`[data-slot-ms="${eightAmMs}"]`);
        }
        if (anchorEl) {
            container.scrollTop = Math.max(0, anchorEl.offsetTop - 12);
        } else {
            container.scrollTop = 0;
        }
    }

    onTitleInput(ev) {
        this.state.title = ev.target.value;
    }

    selectDay(dayIso) {
        const todayMs = this.nowDt.startOf("day").toMillis();
        const day = DateTime.fromISO(dayIso).startOf("day");
        if (day.toMillis() < todayMs || dayIso === this.state.selectedDayIso) {
            return;
        }
        this.state.selectedDayIso = dayIso;
        this.state.startMs = null;
        this.state.endMs = null;
        window.requestAnimationFrame(() => this.scrollToAnchor());
    }

    shiftWeek(deltaWeeks) {
        const today = this.nowDt.startOf("day");
        const candidate = this.shownWeekMonday.plus({ weeks: deltaWeeks });
        if (candidate.toMillis() < this.currentWeekMonday.toMillis()) {
            return;
        }
        const chosen = candidate.toMillis() < today.toMillis() ? today : candidate;
        this.state.selectedDayIso = chosen.toISODate();
        this.state.startMs = null;
        this.state.endMs = null;
        window.requestAnimationFrame(() => this.scrollToAnchor());
    }

    onSlotClick(slot) {
        if (!slot.clickable) {
            return;
        }
        const ms = slot.ms;
        const { startMs, endMs } = this.state;
        const dayEndMs = this.selectedDayDt.plus({ days: 1 }).toMillis();
        const others = this._otherBookings;

        if (startMs === null) {
            this.state.startMs = ms;
            this.state.endMs = null;
            return;
        }
        if (ms === startMs) {
            this.state.startMs = null;
            this.state.endMs = null;
            return;
        }
        if (endMs !== null && ms === endMs) {
            this.state.endMs = null;
            return;
        }
        const blockerMs = this._nextBlocker(startMs, others, dayEndMs);
        if (ms > startMs && ms <= blockerMs) {
            this.state.endMs = ms;
            return;
        }
        if (ms < startMs && endMs !== null && this._nextBlocker(ms, others, dayEndMs) >= endMs) {
            this.state.startMs = ms;
            return;
        }
        this.state.startMs = ms;
        this.state.endMs = null;
    }

    onSubmit() {
        if (!this.canSubmit) {
            return;
        }
        const chosenStart =
            this.preservedStartMs !== null && this.state.startMs === this.preservedStartMs
                ? this.preservedStartMs
                : this.state.startMs;
        this.props.onSave({
            name: this.state.title,
            startMs: chosenStart,
            stopMs: this.state.endMs,
        });
    }
}
