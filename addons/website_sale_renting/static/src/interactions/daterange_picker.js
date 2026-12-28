// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { session } from "@web/session";
import { _t } from "@web/core/l10n/translation";
import { redirect } from "@web/core/utils/urls";
import {
    floatHourToHM,
    formatDisplayDay,
    formatSlotLabel,
    getZonedParts,
    isoFromParts,
    parseDisplayDay,
    parseSlotKey,
    parseUtcString,
    revealTimezoneMismatchHints,
    slotKey,
    zonedToUtcString,
} from "../js/rental_date_utils";

const WEEKDAY_NAMES = ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"];
const MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
];

function defaultDaySlots() {
    return Array.from({ length: 24 }, (_, hour) => ({ hour, minute: 0 }));
}

export class RentalDateRangePicker extends Interaction {
    static selector = ".o_website_sale_daterange_picker";

    dynamicContent = {
        ".o_rental_start_input": {
            "t-on-focus": () => this.openPopover("start"),
            "t-on-click": () => this.openPopover("start"),
            "t-on-change": this.onManualInputChange,
        },
        ".o_rental_end_input": {
            "t-on-focus": () => this.openPopover("end"),
            "t-on-click": () => this.openPopover("end"),
            "t-on-change": this.onManualInputChange,
        },
        ".o_rental_calendar_trigger": {
            "t-on-click.prevent": this.onTriggerClick,
        },
        ".o_rental_clear_btn": {
            "t-on-click.prevent": this.onClearShopRange,
        },
        ".o_rental_start_hour": {
            "t-on-change": this.onStartHourChange,
        },
        ".o_rental_end_hour": {
            "t-on-change": this.onEndHourChange,
        },
    };

    setup() {
        this.mode = this.el.dataset.pickerMode || "product";
        this.websiteTz = this.el.dataset.websiteTz || session.website_tz || "UTC";
        this.periodicity = this.el.dataset.rentPeriodicity || "days";
        this.locked = this.el.dataset.locked === "1";
        this.constraints = null;
        this.popoverEl = null;
        this.activeTarget = "start";
        this.viewYear = new Date().getUTCFullYear();
        this.viewMonth = new Date().getUTCMonth();
        this.startDay = "";
        this.endDay = "";
        this.startSlot = floatHourToHM(this.el.dataset.pickupTime || 0);
        this.endSlot = floatHourToHM(this.el.dataset.returnTime || 0);
        this._onOutsideClick = (ev) => {
            if (this.popoverEl && !this.el.contains(ev.target)) {
                this.closePopover();
            }
        };
        this._onKeyDown = (ev) => {
            if (ev.key === "Escape") {
                this.closePopover();
            }
        };
        this._hydrateInitialState();
    }

    async willStart() {
        if (!this.locked) {
            await this._loadConstraints();
        }
    }

    start() {
        revealTimezoneMismatchHints(document);
        this._syncDisplayInputs();
        if (this._isHourlyActive()) {
            this._populateHourSelectors();
        }
        document.addEventListener("click", this._onOutsideClick);
        document.addEventListener("keydown", this._onKeyDown);
        this.registerCleanup(() => {
            document.removeEventListener("click", this._onOutsideClick);
            document.removeEventListener("keydown", this._onKeyDown);
            this.closePopover();
        });
    }

    _isHourlyActive() {
        const timeRow = this.el.querySelector("#rental_time_selectors");
        return Boolean(timeRow && !timeRow.classList.contains("d-none"));
    }

    _hydrateInitialState() {
        const startDate = parseUtcString(this.el.dataset.startUtc);
        const endDate = parseUtcString(this.el.dataset.endUtc);
        if (startDate) {
            const p = getZonedParts(startDate, this.websiteTz);
            this.startDay = isoFromParts(p);
            this.startSlot = { hour: p.hour, minute: p.minute };
            this.viewYear = p.year;
            this.viewMonth = p.month - 1;
        }
        if (endDate) {
            const p = getZonedParts(endDate, this.websiteTz);
            this.endDay = isoFromParts(p);
            this.endSlot = { hour: p.hour, minute: p.minute };
        }
        this.savedSnapshot = {
            startDay: this.startDay,
            endDay: this.endDay,
            startSlot: { ...this.startSlot },
            endSlot: { ...this.endSlot },
        };
    }

    async _loadConstraints(baseYear = this.viewYear, baseMonth = this.viewMonth) {
        const minDt = new Date(Date.UTC(baseYear, baseMonth - 1, 1));
        const maxDt = new Date(Date.UTC(baseYear, baseMonth + 3, 0, 23, 59, 59));
        try {
            const data = await rpc("/rental/product/constraints", {
                min_date: minDt.toISOString(),
                max_date: maxDt.toISOString(),
            });
            this.constraints = data;
            if (data.website_tz) {
                this.websiteTz = data.website_tz;
            }
        } catch {
            this.constraints = { has_rental_calendar: false, working_days_and_hours: {} };
        }
    }

    _slotsForDay(isoDay) {
        if (!isoDay) {
            return defaultDaySlots();
        }
        if (this.constraints?.has_rental_calendar) {
            return this.constraints.working_days_and_hours?.[isoDay] || [];
        }
        return this.constraints?.working_days_and_hours?.[isoDay] || defaultDaySlots();
    }

    _isDayDisabled(isoDay) {
        if (this.activeTarget === "end" && this._isBeforeMinimumReturn(isoDay)) {
            return true;
        }
        if (!this.constraints?.has_rental_calendar) {
            return false;
        }
        const slots = this.constraints.working_days_and_hours?.[isoDay];
        return !slots || slots.length === 0;
    }

    _isBeforeMinimumReturn(isoDay) {
        const minSeconds = Number(this.constraints?.minimum_rental_duration || 0);
        if (!(minSeconds > 0) || !this.startDay) {
            return false;
        }
        const startUtc = parseUtcString(
            zonedToUtcString(
                this.startDay,
                this.startSlot.hour || 0,
                this.startSlot.minute || 0,
                this.websiteTz
            )
        );
        if (!startUtc) {
            return false;
        }
        const minReturn = new Date(startUtc.getTime() + minSeconds * 1000);
        const minParts = getZonedParts(minReturn, this.websiteTz);
        const minIso = isoFromParts(minParts);
        if (isoDay < minIso) {
            return true;
        }
        if (isoDay > minIso) {
            return false;
        }
        // Same calendar day as the threshold: the chosen return clock must land after it.
        const endMins = (this.endSlot.hour || 0) * 60 + (this.endSlot.minute || 0);
        return endMins < minParts.hour * 60 + minParts.minute;
    }

    _setWarning(message) {
        const box = this.el.querySelector(".o_rental_warning");
        if (!box) {
            return;
        }
        if (message) {
            box.textContent = message;
            box.classList.remove("d-none");
        } else {
            box.textContent = "";
            box.classList.add("d-none");
        }
    }

    _syncDisplayInputs() {
        const startIn = this.el.querySelector(".o_rental_start_input");
        const endIn = this.el.querySelector(".o_rental_end_input");
        const clearBtn = this.el.querySelector(".o_rental_clear_btn");
        if (startIn) {
            startIn.value = formatDisplayDay(this.startDay);
        }
        if (endIn) {
            endIn.value = formatDisplayDay(this.endDay);
        }
        if (clearBtn) {
            clearBtn.classList.toggle("d-none", !(this.startDay && this.endDay));
        }
    }

    _syncHiddenInputs() {
        const hiddenStart = this.el.querySelector('input[name="rental_start_date"]');
        const hiddenEnd = this.el.querySelector('input[name="rental_return_date"]');
        if (!(this.startDay && this.endDay)) {
            if (hiddenStart) hiddenStart.value = "";
            if (hiddenEnd) hiddenEnd.value = "";
            return { startUtc: "", endUtc: "" };
        }
        let sClock = this.startSlot;
        let eClock = this.endSlot;
        if (this.mode === "shop" && !this._isHourlyActive()) {
            const sSlots = this._slotsForDay(this.startDay);
            const eSlots = this._slotsForDay(this.endDay);
            sClock = sSlots.length ? sSlots[0] : { hour: 0, minute: 0 };
            eClock = eSlots.length ? eSlots[eSlots.length - 1] : { hour: 23, minute: 59 };
        } else if (!this._isHourlyActive() && this.mode === "product") {
            sClock = floatHourToHM(this.el.dataset.pickupTime || 0);
            eClock = floatHourToHM(this.el.dataset.returnTime || 0);
        }
        const startUtc = zonedToUtcString(this.startDay, sClock.hour, sClock.minute, this.websiteTz);
        const endUtc = zonedToUtcString(this.endDay, eClock.hour, eClock.minute, this.websiteTz);
        if (hiddenStart) hiddenStart.value = startUtc;
        if (hiddenEnd) hiddenEnd.value = endUtc;
        this.el.dataset.startUtc = startUtc;
        this.el.dataset.endUtc = endUtc;
        return { startUtc, endUtc };
    }

    _populateHourSelectors() {
        const startSel = this.el.querySelector(".o_rental_start_hour");
        const endSel = this.el.querySelector(".o_rental_end_hour");
        if (!startSel || !endSel) {
            return;
        }
        const startSlots = this._slotsForDay(this.startDay);
        const endAllSlots = this._slotsForDay(this.endDay);
        const sameDay = Boolean(this.startDay && this.startDay === this.endDay);

        const usableStart =
            sameDay && startSlots.length > 1 ? startSlots.slice(0, -1) : startSlots;
        startSel.replaceChildren();
        for (const s of usableStart) {
            const opt = document.createElement("option");
            opt.value = slotKey(s.hour, s.minute);
            opt.textContent = formatSlotLabel(s.hour, s.minute);
            startSel.appendChild(opt);
        }
        const desiredStart = slotKey(this.startSlot.hour, this.startSlot.minute);
        if (usableStart.some((s) => slotKey(s.hour, s.minute) === desiredStart)) {
            startSel.value = desiredStart;
        } else if (usableStart.length) {
            startSel.value = slotKey(usableStart[0].hour, usableStart[0].minute);
            this.startSlot = { ...usableStart[0] };
        }

        const startMins = this.startSlot.hour * 60 + this.startSlot.minute;
        const usableEnd = sameDay
            ? endAllSlots.filter((s) => s.hour * 60 + s.minute > startMins)
            : endAllSlots;
        endSel.replaceChildren();
        for (const s of usableEnd) {
            const opt = document.createElement("option");
            opt.value = slotKey(s.hour, s.minute);
            opt.textContent = formatSlotLabel(s.hour, s.minute);
            endSel.appendChild(opt);
        }
        const desiredEnd = slotKey(this.endSlot.hour, this.endSlot.minute);
        if (usableEnd.some((s) => slotKey(s.hour, s.minute) === desiredEnd)) {
            endSel.value = desiredEnd;
        } else if (usableEnd.length) {
            endSel.value = slotKey(usableEnd[0].hour, usableEnd[0].minute);
            this.endSlot = { ...usableEnd[0] };
        }
    }

    onTriggerClick(ev) {
        if (this.locked) {
            return;
        }
        const group = ev.currentTarget.closest(".o_rental_date_input_group");
        const isEnd = Boolean(group?.querySelector(".o_rental_end_input"));
        if (this.popoverEl && this.activeTarget === (isEnd ? "end" : "start")) {
            this.closePopover();
        } else {
            this.openPopover(isEnd ? "end" : "start");
        }
    }

    openPopover(target) {
        if (this.locked) {
            return;
        }
        this.activeTarget = target;
        const anchorIso = target === "end" ? this.endDay || this.startDay : this.startDay;
        if (anchorIso) {
            const [y, m] = anchorIso.split("-").map((v) => parseInt(v, 10));
            this.viewYear = y;
            this.viewMonth = m - 1;
        }
        if (!this.popoverEl) {
            this.popoverEl = document.createElement("div");
            this.popoverEl.className = "o_rental_calendar_popover";
            this.el.appendChild(this.popoverEl);
        }
        this._renderCalendar();
    }

    closePopover() {
        if (this.popoverEl) {
            this.popoverEl.remove();
            this.popoverEl = null;
        }
    }

    async _shiftMonth(delta) {
        const next = new Date(Date.UTC(this.viewYear, this.viewMonth + delta, 1));
        this.viewYear = next.getUTCFullYear();
        this.viewMonth = next.getUTCMonth();
        await this._loadConstraints(this.viewYear, this.viewMonth);
        this._renderCalendar();
    }

    _renderCalendar() {
        if (!this.popoverEl) {
            return;
        }
        const header = document.createElement("div");
        header.className = "d-flex align-items-center justify-content-between mb-2";

        const prevBtn = document.createElement("button");
        prevBtn.type = "button";
        prevBtn.className = "btn btn-sm btn-link text-body p-1";
        prevBtn.setAttribute("aria-label", _t("Previous month"));
        prevBtn.innerHTML = '<i class="oi" data-icon="chevron_left" aria-hidden="true"></i>';
        prevBtn.addEventListener("click", (ev) => {
            ev.stopPropagation();
            this._shiftMonth(-1);
        });

        const title = document.createElement("span");
        title.className = "fw-semibold small";
        title.textContent = `${MONTH_NAMES[this.viewMonth]} ${this.viewYear}`;

        const nextBtn = document.createElement("button");
        nextBtn.type = "button";
        nextBtn.className = "btn btn-sm btn-link text-body p-1";
        nextBtn.setAttribute("aria-label", _t("Next month"));
        nextBtn.innerHTML = '<i class="oi" data-icon="chevron_right" aria-hidden="true"></i>';
        nextBtn.addEventListener("click", (ev) => {
            ev.stopPropagation();
            this._shiftMonth(1);
        });

        header.append(prevBtn, title, nextBtn);

        const grid = document.createElement("div");
        grid.className = "o_rental_cal_grid";
        for (const label of WEEKDAY_NAMES) {
            const cell = document.createElement("div");
            cell.className = "o_rental_cal_weekday";
            cell.textContent = label;
            grid.appendChild(cell);
        }

        const firstWeekday = new Date(Date.UTC(this.viewYear, this.viewMonth, 1)).getUTCDay();
        const totalDays = new Date(Date.UTC(this.viewYear, this.viewMonth + 1, 0)).getUTCDate();
        for (let blank = 0; blank < firstWeekday; blank += 1) {
            grid.appendChild(document.createElement("div"));
        }
        for (let day = 1; day <= totalDays; day += 1) {
            const iso = `${this.viewYear}-${String(this.viewMonth + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "o_rental_cal_day";
            btn.dataset.isoDay = iso;
            btn.textContent = String(day);
            if (this._isDayDisabled(iso)) {
                btn.disabled = true;
                btn.classList.add("is-closed");
            }
            if (iso === this.startDay || iso === this.endDay) {
                btn.classList.add("is-edge");
            } else if (this.startDay && this.endDay && iso > this.startDay && iso < this.endDay) {
                btn.classList.add("is-in-range");
            }
            btn.addEventListener("click", (ev) => {
                ev.stopPropagation();
                this._selectCalendarDay(iso);
            });
            grid.appendChild(btn);
        }
        this.popoverEl.replaceChildren(header, grid);
    }

    _selectCalendarDay(isoDay) {
        if (this.activeTarget === "start") {
            this.startDay = isoDay;
            if (!this.endDay || this.endDay < this.startDay) {
                this.endDay = this.periodicity === "nights" ? this._nextIsoDay(isoDay) : isoDay;
            }
            this._syncDisplayInputs();
            if (this.mode === "shop") {
                this.activeTarget = "end";
                this._renderCalendar();
                return;
            }
            this.closePopover();
        } else {
            this.endDay = isoDay;
            if (!this.startDay || this.endDay < this.startDay) {
                this.startDay = isoDay;
            }
            this._syncDisplayInputs();
            this.closePopover();
        }
        this._commitChange();
    }

    _nextIsoDay(isoDay) {
        const [y, m, d] = isoDay.split("-").map((v) => parseInt(v, 10));
        const next = new Date(Date.UTC(y, m - 1, d + 1));
        return `${next.getUTCFullYear()}-${String(next.getUTCMonth() + 1).padStart(2, "0")}-${String(next.getUTCDate()).padStart(2, "0")}`;
    }

    onManualInputChange() {
        if (this.locked) {
            return;
        }
        const startRaw = this.el.querySelector(".o_rental_start_input")?.value;
        const endRaw = this.el.querySelector(".o_rental_end_input")?.value;
        const parsedStart = parseDisplayDay(startRaw);
        const parsedEnd = parseDisplayDay(endRaw);
        if (!parsedStart && !parsedEnd && this.mode === "shop") {
            this.onClearShopRange();
            return;
        }
        if (!parsedStart || !parsedEnd) {
            this._setWarning(_t("Enter valid pickup and return dates (MM/DD/YYYY)."));
            return;
        }
        this.startDay = parsedStart;
        this.endDay = parsedEnd;
        this._commitChange();
    }

    onStartHourChange(ev) {
        this.startSlot = parseSlotKey(ev.currentTarget.value);
        this._populateHourSelectors();
        this._commitChange();
    }

    onEndHourChange(ev) {
        this.endSlot = parseSlotKey(ev.currentTarget.value);
        this._commitChange();
    }

    onClearShopRange() {
        const url = new URL(window.location.href);
        url.searchParams.delete("start_date");
        url.searchParams.delete("end_date");
        url.searchParams.delete("rent_only");
        redirect(url.pathname + (url.searchParams.toString() ? `?${url.searchParams}` : ""));
    }

    _commitChange() {
        if (this._isHourlyActive()) {
            this._populateHourSelectors();
        }
        this._syncDisplayInputs();
        const { startUtc, endUtc } = this._syncHiddenInputs();
        if (!(startUtc && endUtc)) {
            return;
        }
        if (parseUtcString(endUtc) <= parseUtcString(startUtc)) {
            this._setWarning(_t("Select a return date and time strictly later than pickup."));
            return;
        }
        this._setWarning("");
        if (this.mode === "shop") {
            const url = new URL(window.location.href);
            url.searchParams.set("start_date", startUtc);
            url.searchParams.set("end_date", endUtc);
            url.searchParams.set("rent_only", "true");
            redirect(`${url.pathname}?${url.searchParams.toString()}`);
            return;
        }
        this.el.dispatchEvent(
            new CustomEvent("rental_period_changed", {
                bubbles: true,
                detail: {
                    startDate: startUtc,
                    endDate: endUtc,
                    revert: (message) => {
                        this.startDay = this.savedSnapshot.startDay;
                        this.endDay = this.savedSnapshot.endDay;
                        this.startSlot = { ...this.savedSnapshot.startSlot };
                        this.endSlot = { ...this.savedSnapshot.endSlot };
                        this._syncDisplayInputs();
                        if (this._isHourlyActive()) {
                            this._populateHourSelectors();
                        }
                        this._syncHiddenInputs();
                        this._setWarning(message);
                    },
                    accept: () => {
                        this.savedSnapshot = {
                            startDay: this.startDay,
                            endDay: this.endDay,
                            startSlot: { ...this.startSlot },
                            endSlot: { ...this.endSlot },
                        };
                        this._setWarning("");
                    },
                },
            })
        );
    }
}

registry
    .category("public.interactions")
    .add("website_sale_renting.daterange_picker", RentalDateRangePicker);
