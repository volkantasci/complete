// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { onWillStart, proxy } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { deserializeDateTime, serializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { AttendeeCalendarController } from "@calendar/views/attendee_calendar/attendee_calendar_controller";
import { AttendeeCalendarSidePanel } from "@calendar/views/attendee_calendar/side_panel/attendee_calendar_side_panel";
import { AttendeeCalendarCommonRenderer } from "@calendar/views/attendee_calendar/common/attendee_calendar_common_renderer";

const { DateTime } = luxon;

async function copyUrlToClipboard(url, notification, message) {
    if (url) {
        try {
            await browser.navigator.clipboard.writeText(url);
        } catch {
            // Clipboard unavailable in restricted contexts
        }
    }
    notification.add(message || _t("Link copied to clipboard!"), { type: "success" });
}

patch(AttendeeCalendarController, {
    components: {
        ...AttendeeCalendarController.components,
        Dropdown,
        DropdownItem,
    },
});

patch(AttendeeCalendarController.prototype, {
    setup() {
        super.setup();
        this.notification = useService("notification");
        this.appointmentState = proxy({
            isManager: false,
            bookingPages: [],
            bookingPagesOpen: true,
            activeOverlayTypeId: null,
            overlaySlots: [],
            slotEditMode: false,
            editAppointment: null,
            pickedSlots: [],
        });
        this.model.appointmentState = this.appointmentState;
        this.model.appointmentCallbacks = {
            onToggleBookingPageOverlay: (id) => this.onToggleBookingPageOverlay(id),
            onCopyBookingPageLink: (id) => this.onCopyBookingPageLink(id),
            onEditBookingPageSlots: (id) =>
                this.enterAppointmentSlotEditMode(id, { copyLink: false }),
            onSaveAndCopySlotUrl: () => this.onSaveAndCopySlotUrl(),
            onOpenSlotOptions: () => this.onOpenSlotOptions(),
            onPickAppointmentSlot: (start, end, allday) =>
                this.onPickAppointmentSlot(start, end, allday),
            onDeletePickedAppointmentSlot: (slotId) => this.onDeletePickedAppointmentSlot(slotId),
        };

        onWillStart(async () => {
            const [isMgr, pages] = await Promise.all([
                user.hasGroup("appointment.group_appointment_manager"),
                this.orm.searchRead(
                    "appointment.type",
                    [
                        ["active", "=", true],
                        ["schedule_based_on", "=", "users"],
                        ["category", "!=", "anytime"],
                    ],
                    ["id", "name", "category", "appointment_tz"],
                    { order: "sequence, id", limit: 20 }
                ),
            ]);
            this.appointmentState.isManager = Boolean(isMgr);
            this.appointmentState.bookingPages = pages || [];

            const editId = this.props.context?.appointment_slot_edit_type_id;
            if (editId) {
                await this.enterAppointmentSlotEditMode(editId, { copyLink: false });
            }
        });
    },

    get showAddClosingDayButton() {
        return Boolean(
            this.appointmentState.isManager &&
                (this.props.context?.default_appointment_type_id ||
                    this.props.context?.search_default_group_by_resources ||
                    this.props.context?.search_default_group_by_organizer)
        );
    },

    async onShareMyAvailabilities() {
        const info = await rpc("/appointment/appointment_type/search_create_anytime", {});
        if (info?.book_url) {
            await copyUrlToClipboard(info.book_url, this.notification);
        }
    },

    async onShareOneTimeLink() {
        const [newId] = await this.orm.create("appointment.type", [
            {
                name: _t("My Availabilities"),
                category: "custom",
                schedule_based_on: "users",
                staff_user_ids: [[6, 0, [user.userId]]],
                appointment_duration: 1.0,
                is_published: false,
            },
        ]);
        await this.enterAppointmentSlotEditMode(newId, { copyLink: true });
    },

    async onShareNewAppointment() {
        await this.actionService.doAction(
            {
                type: "ir.actions.act_window",
                name: _t("Configure Appointment"),
                res_model: "appointment.type",
                views: [[false, "form"]],
                target: "new",
                context: {
                    form_view_ref: "appointment.appointment_type_view_form_insert_in_calendar",
                    default_schedule_based_on: "users",
                },
            },
            {
                onClose: async () => {
                    await this.refreshBookingPages();
                },
            }
        );
    },

    async onAddClosingDayCalendar() {
        await this.actionService.doAction({
            type: "ir.actions.act_window",
            name: _t("Add Closing Day"),
            res_model: "appointment.leave",
            views: [[false, "form"]],
            target: "new",
        });
    },

    async refreshBookingPages() {
        const pages = await this.orm.searchRead(
            "appointment.type",
            [
                ["active", "=", true],
                ["schedule_based_on", "=", "users"],
                ["category", "!=", "anytime"],
            ],
            ["id", "name", "category", "appointment_tz"],
            { order: "sequence, id", limit: 20 }
        );
        this.appointmentState.bookingPages = pages || [];
    },

    async enterAppointmentSlotEditMode(appointmentTypeId, { copyLink = false } = {}) {
        const info = await rpc("/appointment/appointment_type/get_calendar_slot_editor_info", {
            appointment_type_id: appointmentTypeId,
        });
        if (!info || !info.id) {
            return;
        }
        this.appointmentState.slotEditMode = true;
        this.appointmentState.editAppointment = info;
        this.appointmentState.pickedSlots = info.slots || [];
        this.appointmentState.activeOverlayTypeId = null;
        this.appointmentState.overlaySlots = [];

        this.notification.add(_t("Pick your availabilities."), { type: "info" });
        if (copyLink && info.book_url) {
            await copyUrlToClipboard(info.book_url, this.notification);
        }
        this.model.notify();
    },

    async onPickAppointmentSlot(startDt, endDt, allday = false) {
        const editAppt = this.appointmentState.editAppointment;
        if (!editAppt?.id) {
            return;
        }
        const now = DateTime.now();
        if (endDt <= now) {
            return;
        }
        const startStr = serializeDateTime(startDt);
        const endStr = serializeDateTime(endDt);
        const [slotId] = await this.orm.create("appointment.slot", [
            {
                appointment_type_id: editAppt.id,
                start_datetime: startStr,
                end_datetime: endStr,
                allday: Boolean(allday),
            },
        ]);
        this.appointmentState.pickedSlots = [
            ...this.appointmentState.pickedSlots,
            {
                id: slotId,
                start_datetime: startStr,
                end_datetime: endStr,
                allday: Boolean(allday),
            },
        ];
        this.model.notify();
    },

    async onDeletePickedAppointmentSlot(slotId) {
        if (!slotId) {
            return;
        }
        await this.orm.unlink("appointment.slot", [slotId]);
        this.appointmentState.pickedSlots = this.appointmentState.pickedSlots.filter(
            (s) => s.id !== slotId
        );
        this.model.notify();
    },

    async onSaveAndCopySlotUrl() {
        const url = this.appointmentState.editAppointment?.book_url;
        if (url) {
            await copyUrlToClipboard(url, this.notification);
        }
        this.appointmentState.slotEditMode = false;
        this.appointmentState.editAppointment = null;
        this.appointmentState.pickedSlots = [];
        await this.refreshBookingPages();
        this.model.notify();
    },

    async onOpenSlotOptions() {
        const editAppt = this.appointmentState.editAppointment;
        if (!editAppt?.id) {
            return;
        }
        await this.actionService.doAction(
            {
                type: "ir.actions.act_window",
                name: _t("Configure Appointment"),
                res_model: "appointment.type",
                res_id: editAppt.id,
                views: [[false, "form"]],
                target: "new",
                context: {
                    form_view_ref: "appointment.appointment_type_view_form_insert_in_calendar",
                },
            },
            {
                onClose: async () => {
                    const refreshed = await rpc(
                        "/appointment/appointment_type/get_calendar_slot_editor_info",
                        { appointment_type_id: editAppt.id }
                    );
                    if (refreshed?.id) {
                        this.appointmentState.editAppointment = refreshed;
                    }
                },
            }
        );
    },

    async onCopyBookingPageLink(appointmentTypeId) {
        const info = await rpc("/appointment/appointment_type/get_calendar_slot_editor_info", {
            appointment_type_id: appointmentTypeId,
        });
        if (info?.book_url) {
            await copyUrlToClipboard(info.book_url, this.notification);
        }
    },

    async onToggleBookingPageOverlay(appointmentTypeId) {
        if (this.appointmentState.activeOverlayTypeId === appointmentTypeId) {
            this.appointmentState.activeOverlayTypeId = null;
            this.appointmentState.overlaySlots = [];
            this.model.notify();
            return;
        }
        const rangeStart = serializeDateTime(this.model.rangeStart || DateTime.now());
        const rangeEnd = serializeDateTime(
            this.model.rangeEnd || DateTime.now().plus({ days: 14 })
        );
        const slots = await this.orm.call(
            "appointment.type",
            "calendar_get_available_slots",
            [[appointmentTypeId], rangeStart, rangeEnd]
        );
        this.appointmentState.activeOverlayTypeId = appointmentTypeId;
        this.appointmentState.overlaySlots = slots || [];
        this.model.notify();
    },
});

patch(AttendeeCalendarSidePanel.prototype, {
    get appointmentState() {
        return this.props.model.appointmentState;
    },

    get appointmentCallbacks() {
        return this.props.model.appointmentCallbacks || {};
    },

    toggleBookingPages() {
        if (this.appointmentState) {
            this.appointmentState.bookingPagesOpen = !this.appointmentState.bookingPagesOpen;
        }
    },
});

patch(AttendeeCalendarCommonRenderer.prototype, {
    mapRecordsToEvents() {
        const events = super.mapRecordsToEvents(...arguments);
        const state = this.props.model.appointmentState;
        if (!state) {
            return events;
        }
        if (state.slotEditMode) {
            const now = DateTime.now();
            const rangeStart = this.props.model.rangeStart || now.startOf("week");
            if (rangeStart < now) {
                events.push({
                    id: "o_appt_past_bg",
                    start: rangeStart.toISO(),
                    end: now.toISO(),
                    display: "background",
                    classNames: ["o_appointment_past_bg"],
                });
            }
            for (const sl of state.pickedSlots || []) {
                const startDt = deserializeDateTime(sl.start_datetime);
                const endDt = deserializeDateTime(sl.end_datetime);
                if (!startDt || !endDt) {
                    continue;
                }
                const label = `${startDt.toFormat("hh:mm a")} - ${endDt.toFormat("hh:mm a")}`;
                events.push({
                    id: `o_appt_slot_${sl.id}`,
                    title: label,
                    start: startDt.toISO(),
                    end: endDt.toISO(),
                    allDay: Boolean(sl.allday),
                    editable: false,
                    classNames: ["o_appointment_picked_slot_event"],
                    extendedProps: { isAppointmentPickedSlot: true, slotId: sl.id },
                });
            }
        } else if (state.overlaySlots && state.overlaySlots.length) {
            for (const [idx, sl] of state.overlaySlots.entries()) {
                const startDt = deserializeDateTime(sl.start);
                const endDt = deserializeDateTime(sl.stop);
                if (!startDt || !endDt) {
                    continue;
                }
                events.push({
                    id: `o_appt_overlay_${idx}`,
                    start: startDt.toISO(),
                    end: endDt.toISO(),
                    display: "background",
                    classNames: ["o_appointment_overlay_slot_bg"],
                });
            }
        }
        return events;
    },

    eventClassNames({ el, event }) {
        const classes = super.eventClassNames(...arguments);
        if (event.extendedProps?.isAppointmentPickedSlot) {
            classes.push("o_appointment_picked_slot_event");
        } else if (this.props.model.appointmentState?.slotEditMode) {
            classes.push("o_appointment_dimmed_event");
        }
        return classes;
    },

    onSelect(info) {
        const state = this.props.model.appointmentState;
        const cb = this.props.model.appointmentCallbacks;
        if (state?.slotEditMode && cb?.onPickAppointmentSlot) {
            const start = DateTime.fromJSDate(info.start);
            const end = DateTime.fromJSDate(info.end);
            this.fc().unselect();
            cb.onPickAppointmentSlot(start, end, Boolean(info.allDay));
            return;
        }
        return super.onSelect(...arguments);
    },

    onDateClick(info) {
        const state = this.props.model.appointmentState;
        const cb = this.props.model.appointmentCallbacks;
        if (state?.slotEditMode && cb?.onPickAppointmentSlot) {
            const start = DateTime.fromJSDate(info.date);
            const durationH = state.editAppointment?.appointment_duration || 1;
            const end = start.plus({ minutes: Math.round(durationH * 60) });
            cb.onPickAppointmentSlot(start, end, Boolean(info.allDay));
            return;
        }
        return super.onDateClick(...arguments);
    },

    onClick(info) {
        if (info.event?.extendedProps?.isAppointmentPickedSlot) {
            const slotId = info.event.extendedProps.slotId;
            this.props.model.appointmentCallbacks?.onDeletePickedAppointmentSlot?.(slotId);
            return;
        }
        return super.onClick(...arguments);
    },
});
