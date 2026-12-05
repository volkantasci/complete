// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

const STORAGE_KEY = "appointment_recent_tokens";

async function jsonRpc(url, params) {
    return rpc(url, params || {});
}

    function readStoredTokens() {
        try {
            const raw = window.localStorage.getItem(STORAGE_KEY);
            const arr = JSON.parse(raw || "[]");
            return Array.isArray(arr) ? arr.filter((t) => typeof t === "string" && t) : [];
        } catch {
            return [];
        }
    }

    function storeToken(token) {
        if (!token) {
            return;
        }
        try {
            const tokens = readStoredTokens().filter((t) => t !== token);
            tokens.unshift(token);
            window.localStorage.setItem(STORAGE_KEY, JSON.stringify(tokens.slice(0, 20)));
        } catch {
            // localStorage unavailable
        }
    }

    function initStep1(wrap) {
        const typeId = parseInt(wrap.dataset.appointmentTypeId, 10);
        const scheduleBasedOn = wrap.dataset.scheduleBasedOn || "users";
        const isAutoAssign = wrap.dataset.isAutoAssign === "1";
        const isDateFirst = wrap.dataset.isDateFirst === "1";
        const manageCapacity = wrap.dataset.manageCapacity === "1";
        const inviteToken = wrap.dataset.inviteToken || "";
        const filterStaff = wrap.dataset.filterStaff || "";
        const filterResources = wrap.dataset.filterResources || "";
        const rescheduleToken = wrap.dataset.rescheduleToken || "";

        let months = [];
        try {
            months = JSON.parse(wrap.dataset.initialMonths || "[]");
        } catch {
            months = [];
        }

        const calPanel = document.getElementById("o_appointment_calendar_panel");
        const dateToggle = document.getElementById("o_appointment_date_toggle");
        const dateLabel = document.getElementById("o_appointment_date_label");
        const monthTitle = document.getElementById("o_appointment_month_title");
        const prevBtn = document.getElementById("o_appointment_prev_month");
        const nextBtn = document.getElementById("o_appointment_next_month");
        const calBody = document.getElementById("o_appointment_cal_body");
        const slotsSection = document.getElementById("o_appointment_slots_section");
        const slotsGrid = document.getElementById("o_appointment_slots_grid");
        const noSlotsBox = document.getElementById("o_appointment_no_slots");
        const entitySelect = document.getElementById("o_appointment_entity_select");
        const capSelect = document.getElementById("o_appointment_capacity_select");
        const tzSelect = document.getElementById("o_appointment_tz_select");
        const continueBtn = document.getElementById("o_appointment_continue_btn");
        const dateFirstWrap = document.getElementById("o_appointment_date_first_entity_wrap");
        const dateFirstSelect = document.getElementById("o_appointment_date_first_entity");

        const state = {
            monthIdx: 0,
            selectedDay: wrap.dataset.firstDate || "",
            selectedSlot: null,
            timezone: wrap.dataset.timezone || "UTC",
            askedCapacity: capSelect ? parseInt(capSelect.value, 10) || 1 : 1,
            entityId: entitySelect ? entitySelect.value : "",
        };

        function findDayCell(dayStr) {
            for (const m of months) {
                for (const wk of m.weeks) {
                    for (const cell of wk) {
                        if (cell.in_month && cell.day_str === dayStr) {
                            return cell;
                        }
                    }
                }
            }
            return null;
        }

        function formatDateButtonLabel(cell) {
            if (!cell) {
                return "Select a date";
            }
            if (cell.is_today) {
                return "Today";
            }
            const parts = cell.day_str.split("-").map((n) => parseInt(n, 10));
            const dt = new Date(parts[0], parts[1] - 1, parts[2]);
            return dt.toLocaleDateString(undefined, {
                weekday: "short",
                month: "short",
                day: "numeric",
            });
        }

        function updateHiddenRescheduleInputs() {
            const slot = state.selectedSlot;
            const dtEl = document.getElementById("o_reschedule_datetime");
            const durEl = document.getElementById("o_reschedule_duration");
            const staffEl = document.getElementById("o_reschedule_staff");
            const resEl = document.getElementById("o_reschedule_resource");
            const tzEl = document.getElementById("o_reschedule_tz");
            if (!dtEl || !slot) {
                return;
            }
            dtEl.value = slot.utc_datetime;
            if (durEl) {
                durEl.value = slot.duration;
            }
            if (tzEl) {
                tzEl.value = state.timezone;
            }
            const chosenEntity =
                !isAutoAssign && isDateFirst && dateFirstSelect
                    ? dateFirstSelect.value
                    : state.entityId;
            if (scheduleBasedOn === "users" && staffEl) {
                staffEl.value = chosenEntity || slot.staff_user_id || "";
            }
            if (scheduleBasedOn === "resources" && resEl) {
                resEl.value = chosenEntity || "";
            }
        }

        function renderDateFirstEntityPicker(slot) {
            if (!dateFirstWrap || !dateFirstSelect) {
                return;
            }
            if (isAutoAssign || !isDateFirst || !slot) {
                dateFirstWrap.classList.add("d-none");
                return;
            }
            const items =
                scheduleBasedOn === "users"
                    ? slot.available_staff_users || []
                    : slot.available_resources || [];
            if (items.length <= 1) {
                dateFirstWrap.classList.add("d-none");
                return;
            }
            dateFirstSelect.innerHTML = "";
            for (const item of items) {
                const opt = document.createElement("option");
                opt.value = String(item.id);
                opt.textContent = item.name;
                dateFirstSelect.appendChild(opt);
            }
            dateFirstWrap.classList.remove("d-none");
        }

        function renderSlots() {
            if (!slotsGrid || !slotsSection) {
                return;
            }
            const cell = findDayCell(state.selectedDay);
            const slots = cell ? cell.slots : [];
            if (dateLabel) {
                dateLabel.textContent = formatDateButtonLabel(cell);
            }
            slotsGrid.innerHTML = "";
            if (!slots.length) {
                state.selectedSlot = null;
                slotsSection.classList.add("d-none");
                if (continueBtn) {
                    continueBtn.classList.add("d-none");
                }
                if (noSlotsBox) {
                    noSlotsBox.classList.remove("d-none");
                }
                return;
            }
            if (noSlotsBox) {
                noSlotsBox.classList.add("d-none");
            }
            slotsSection.classList.remove("d-none");
            if (continueBtn) {
                continueBtn.classList.remove("d-none");
            }

            if (
                !state.selectedSlot ||
                !slots.some((s) => s.utc_datetime === state.selectedSlot.utc_datetime)
            ) {
                state.selectedSlot = slots[0];
            }

            for (const slot of slots) {
                const btn = document.createElement("button");
                btn.type = "button";
                btn.className = "o_appointment_slot_btn btn";
                if (state.selectedSlot && slot.utc_datetime === state.selectedSlot.utc_datetime) {
                    btn.classList.add("o_slot_selected");
                }
                btn.textContent = slot.hours;
                btn.dataset.utcDatetime = slot.utc_datetime;
                btn.addEventListener("click", () => {
                    state.selectedSlot = slot;
                    renderSlots();
                });
                slotsGrid.appendChild(btn);
            }
            renderDateFirstEntityPicker(state.selectedSlot);
            updateHiddenRescheduleInputs();
        }

        function renderCalendar() {
            if (!months.length) {
                if (calBody) {
                    calBody.innerHTML = "";
                }
                if (monthTitle) {
                    monthTitle.textContent = "";
                }
                renderSlots();
                return;
            }
            if (state.monthIdx < 0) {
                state.monthIdx = 0;
            }
            if (state.monthIdx >= months.length) {
                state.monthIdx = months.length - 1;
            }
            const month = months[state.monthIdx];
            if (monthTitle) {
                monthTitle.textContent = month.month;
            }
            if (prevBtn) {
                prevBtn.classList.toggle("invisible", state.monthIdx <= 0);
            }
            if (nextBtn) {
                nextBtn.classList.toggle("invisible", state.monthIdx >= months.length - 1);
            }
            if (calBody) {
                calBody.innerHTML = "";
                for (const week of month.weeks) {
                    const tr = document.createElement("tr");
                    for (const cell of week) {
                        const td = document.createElement("td");
                        if (cell.is_weekend) {
                            td.className = "o_weekend_col";
                        }
                        if (cell.in_month) {
                            if (cell.slots && cell.slots.length) {
                                const btn = document.createElement("button");
                                btn.type = "button";
                                btn.className = "o_appointment_day_btn btn";
                                if (cell.day_str === state.selectedDay) {
                                    btn.classList.add("o_day_selected");
                                }
                                if (cell.is_today) {
                                    btn.classList.add("o_day_today");
                                }
                                btn.dataset.day = cell.day_str;
                                const sp = document.createElement("span");
                                sp.textContent = String(cell.day_num);
                                btn.appendChild(sp);
                                btn.addEventListener("click", () => {
                                    state.selectedDay = cell.day_str;
                                    state.selectedSlot = null;
                                    renderCalendar();
                                });
                                td.appendChild(btn);
                            } else {
                                const sp = document.createElement("span");
                                sp.className = "o_appointment_day_muted text-muted";
                                sp.textContent = String(cell.day_num);
                                td.appendChild(sp);
                            }
                        }
                        tr.appendChild(td);
                    }
                    calBody.appendChild(tr);
                }
            }
            renderSlots();
        }

        async function refreshAvailability() {
            const payload = {
                timezone: state.timezone,
                asked_capacity: state.askedCapacity,
                invite_token: inviteToken || undefined,
                filter_staff_user_ids: filterStaff || undefined,
                filter_resource_ids: filterResources || undefined,
            };
            if (state.entityId) {
                if (scheduleBasedOn === "users") {
                    payload.staff_user_id = parseInt(state.entityId, 10);
                } else {
                    payload.resource_id = parseInt(state.entityId, 10);
                }
            }
            try {
                const res = await jsonRpc(`/appointment/${typeId}/get_availability_data`, payload);
                months = res.months || [];
                state.monthIdx = res.first_month_index || 0;
                state.selectedDay = res.first_available_date || "";
                state.selectedSlot = null;
                renderCalendar();
            } catch {
                // Keep existing state if request fails
            }
        }

        if (dateToggle && calPanel) {
            dateToggle.addEventListener("click", () => {
                const hidden = calPanel.classList.toggle("d-none");
                dateToggle.classList.toggle("active", !hidden);
            });
        }
        if (prevBtn) {
            prevBtn.addEventListener("click", () => {
                if (state.monthIdx > 0) {
                    state.monthIdx -= 1;
                    renderCalendar();
                }
            });
        }
        if (nextBtn) {
            nextBtn.addEventListener("click", () => {
                if (state.monthIdx < months.length - 1) {
                    state.monthIdx += 1;
                    renderCalendar();
                }
            });
        }
        if (entitySelect) {
            entitySelect.addEventListener("change", () => {
                state.entityId = entitySelect.value;
                refreshAvailability();
            });
        }
        if (capSelect) {
            capSelect.addEventListener("change", () => {
                state.askedCapacity = parseInt(capSelect.value, 10) || 1;
                refreshAvailability();
            });
        }
        if (tzSelect) {
            tzSelect.addEventListener("change", () => {
                state.timezone = tzSelect.value;
                refreshAvailability();
            });
        }
        if (dateFirstSelect) {
            dateFirstSelect.addEventListener("change", () => {
                updateHiddenRescheduleInputs();
            });
        }

        if (continueBtn && !rescheduleToken) {
            continueBtn.addEventListener("click", () => {
                if (!state.selectedSlot) {
                    return;
                }
                const params = new URLSearchParams();
                params.set("date_time", state.selectedSlot.utc_datetime);
                params.set("duration", String(state.selectedSlot.duration));
                params.set("timezone", state.timezone);
                if (manageCapacity) {
                    params.set("asked_capacity", String(state.askedCapacity));
                }
                const chosenEntity =
                    !isAutoAssign && isDateFirst && dateFirstSelect && !dateFirstWrap.classList.contains("d-none")
                        ? dateFirstSelect.value
                        : state.entityId;
                if (scheduleBasedOn === "users") {
                    const uid = chosenEntity || state.selectedSlot.staff_user_id;
                    if (uid) {
                        params.set("staff_user_id", String(uid));
                    }
                } else if (chosenEntity) {
                    params.set("resource_selected_id", String(chosenEntity));
                }
                if (inviteToken) {
                    params.set("invite_token", inviteToken);
                }
                if (filterStaff) {
                    params.set("filter_staff_user_ids", filterStaff);
                }
                if (filterResources) {
                    params.set("filter_resource_ids", filterResources);
                }
                window.location.href = `/appointment/${typeId}/info?${params.toString()}`;
            });
        }

        // Load upcoming appointment reminder banner
        const banner = document.getElementById("o_appointment_upcoming_banner");
        const tokens = readStoredTokens();
        if (banner) {
            jsonRpc("/appointment/get_upcoming_appointments", {
                access_tokens: tokens,
                timezone: state.timezone,
            })
                .then((items) => {
                    if (!items || !items.length) {
                        return;
                    }
                    const first = items[0];
                    banner.className =
                        "alert o_appointment_upcoming_alert alert-dismissible fade show d-flex align-items-center justify-content-between mb-3";
                    banner.setAttribute("role", "status");
                    const textSpan = document.createElement("span");
                    textSpan.textContent = `You already booked "${first.name}" on `;
                    const link = document.createElement("a");
                    link.href = first.url;
                    link.className = "fw-semibold text-decoration-none";
                    link.textContent = first.start_formatted;
                    textSpan.appendChild(link);
                    const closeBtn = document.createElement("button");
                    closeBtn.type = "button";
                    closeBtn.className = "btn-close";
                    closeBtn.setAttribute("aria-label", "Close");
                    closeBtn.addEventListener("click", () => banner.classList.add("d-none"));
                    banner.innerHTML = "";
                    banner.appendChild(textSpan);
                    banner.appendChild(closeBtn);
                })
                .catch(() => {});
        }

        renderCalendar();
    }

    function initStep2() {
        const toggleBtn = document.getElementById("o_appt_toggle_guests");
        const guestsBox = document.getElementById("o_appt_guests_box");
        if (toggleBtn && guestsBox) {
            toggleBtn.addEventListener("click", () => {
                guestsBox.classList.toggle("d-none");
            });
        }
    }

    function initStep3(wrap) {
        const token = wrap.dataset.eventToken || "";
        const isActive = wrap.dataset.eventActive === "1";
        if (token && isActive) {
            storeToken(token);
        }

        const copyBtn = document.getElementById("o_appointment_copy_video_btn");
        if (copyBtn) {
            copyBtn.addEventListener("click", async () => {
                const url = copyBtn.dataset.copyUrl || "";
                try {
                    await navigator.clipboard.writeText(url);
                } catch {
                    // Fallback ignored in restricted environments
                }
                const span = copyBtn.querySelector("span");
                if (span) {
                    const prev = span.textContent;
                    span.textContent = "Copied!";
                    setTimeout(() => {
                        span.textContent = prev;
                    }, 1800);
                }
            });
        }

        const showAddBtn = document.getElementById("o_appointment_show_add_guests");
        const addPanel = document.getElementById("o_appointment_add_guests_panel");
        const cancelAddBtn = document.getElementById("o_appointment_cancel_guests");
        const submitAddBtn = document.getElementById("o_appointment_submit_guests");
        const addInput = document.getElementById("o_appointment_add_guests_input");
        const addErr = document.getElementById("o_appointment_add_guests_error");
        const guestList = document.getElementById("o_appointment_guest_list");

        if (showAddBtn && addPanel) {
            showAddBtn.addEventListener("click", () => {
                addPanel.classList.remove("d-none");
                showAddBtn.classList.add("d-none");
                addInput?.focus();
            });
        }
        if (cancelAddBtn && addPanel && showAddBtn) {
            cancelAddBtn.addEventListener("click", () => {
                addPanel.classList.add("d-none");
                showAddBtn.classList.remove("d-none");
                if (addErr) {
                    addErr.classList.add("d-none");
                }
            });
        }
        if (submitAddBtn && addInput && token) {
            submitAddBtn.addEventListener("click", async () => {
                if (addErr) {
                    addErr.classList.add("d-none");
                }
                try {
                    const res = await jsonRpc(`/calendar/${token}/add_attendees_from_emails`, {
                        emails_str: addInput.value || "",
                    });
                    if (res.error) {
                        if (addErr) {
                            addErr.textContent = res.error;
                            addErr.classList.remove("d-none");
                        }
                        return;
                    }
                    if (guestList && Array.isArray(res.attendees)) {
                        guestList.innerHTML = "";
                        for (const att of res.attendees) {
                            const li = document.createElement("li");
                            li.className = "d-flex align-items-center gap-2";
                            const icon = document.createElement("i");
                            if (att.state === "accepted") {
                                icon.className = "oi text-success";
                                icon.setAttribute("data-icon", "check");
                            } else if (att.state === "declined") {
                                icon.className = "oi text-danger";
                                icon.setAttribute("data-icon", "close");
                            } else {
                                icon.className = "oi text-warning";
                                icon.setAttribute("data-icon", "help");
                            }
                            const sp = document.createElement("span");
                            sp.textContent = att.name;
                            li.appendChild(icon);
                            li.appendChild(sp);
                            guestList.appendChild(li);
                        }
                    }
                    addInput.value = "";
                    addPanel?.classList.add("d-none");
                    showAddBtn?.classList.remove("d-none");
                } catch (err) {
                    if (addErr) {
                        addErr.textContent = err.message || "Unable to add guests.";
                        addErr.classList.remove("d-none");
                    }
                }
            });
        }
    }

export class AppointmentBookingInteraction extends Interaction {
    static selector = "[data-appointment-step]";

    start() {
        const step = this.el.dataset.appointmentStep;
        if (step === "1") {
            initStep1(this.el);
        } else if (step === "2") {
            initStep2();
        } else if (step === "3") {
            initStep3(this.el);
        }
    }
}

registry
    .category("public.interactions")
    .add("appointment.booking_interaction", AppointmentBookingInteraction);
