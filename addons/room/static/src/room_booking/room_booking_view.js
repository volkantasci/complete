/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */
import {
    Component,
    markup,
    onMounted,
    onWillStart,
    onWillUnmount,
    proxy,
    t,
    useProps,
    whenReady,
} from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { MainComponentsContainer } from "@web/core/main_components_container";
import { rpc } from "@web/core/network/rpc";
import { registry as appRegistry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { mountComponent } from "@web/env";
import { RoomBookingForm } from "./room_booking_form";
import { RoomBookingRemainingTime } from "./room_booking_remaining_time";
import { RoomDisplayTime } from "./room_display_time";

const { DateTime } = luxon;

const REFRESH_INTERVAL = 1000;
const INACTIVITY_TIMEOUT = 120000;
const HEX_COLOR_PATTERN = /^#[0-9a-fA-F]{6}$/;

const QUICK_DURATIONS = [
    { minutes: 15, getLabel: () => _t("15 min") },
    { minutes: 30, getLabel: () => _t("30 min") },
    { minutes: 60, getLabel: () => _t("1 hour") },
];

function sanitizeHex(candidate, fallback) {
    return typeof candidate === "string" && HEX_COLOR_PATTERN.test(candidate.trim())
        ? candidate.trim()
        : fallback;
}

function parseServerUtcMs(raw) {
    if (!raw) {
        return null;
    }
    const iso = String(raw).includes("T") ? String(raw) : String(raw).replace(" ", "T");
    const withZone = iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`;
    const parsed = DateTime.fromISO(withZone, { zone: "utc" });
    return parsed.isValid ? parsed.toMillis() : null;
}

function toServerUtcString(ms) {
    return DateTime.fromMillis(ms, { zone: "utc" }).toFormat("yyyy-MM-dd HH:mm:ss");
}

function hydrateBooking(raw) {
    const startMs = parseServerUtcMs(raw.start_datetime);
    const stopMs = parseServerUtcMs(raw.stop_datetime);
    if (startMs === null || stopMs === null) {
        return null;
    }
    return {
        id: raw.id,
        name: raw.name || _t("Public Booking"),
        organizer_id: raw.organizer_id || false,
        startMs,
        stopMs,
    };
}

function sortByStart(list) {
    return [...list].sort((a, b) => a.startMs - b.startMs || a.id - b.id);
}

function isRunningStandalone() {
    return (
        window.matchMedia?.("(display-mode: standalone)").matches ||
        window.navigator.standalone === true
    );
}

export class RoomBookingView extends Component {
    static template = "room.RoomBookingView";
    static components = {
        MainComponentsContainer,
        RoomBookingForm,
        RoomBookingRemainingTime,
        RoomDisplayTime,
    };

    props = useProps({
        roomId: t.number(),
        roomName: t.string(),
        roomDescription: t.string().optional(""),
        accessToken: t.string(),
        bookableBgColor: t.string().optional("#83c5be"),
        bookedBgColor: t.string().optional("#dd2d4a"),
        backgroundUrl: t.string().optional(""),
    });

    setup() {
        this.busService = useService("bus_service");
        this.notification = useService("notification");
        const dismissKey = `room_kiosk_install_hidden_${this.props.roomId}`;
        this.dismissStorageKey = dismissKey;
        this.deferredInstallPrompt = null;
        this.state = proxy({
            nowMs: Date.now(),
            bookings: [],
            mode: "main",
            quickTitle: "",
            editingBooking: null,
            confirmModal: null,
            submitting: false,
            toastMessage: "",
            installDismissed:
                isRunningStandalone() || window.localStorage?.getItem(dismissKey) === "1",
        });

        this._clockHandle = null;
        this._idleHandle = null;
        this._toastHandle = null;
        this._onActivity = () => this._armInactivityTimer();
        this._onInstallPrompt = (ev) => {
            ev.preventDefault();
            this.deferredInstallPrompt = ev;
        };

        onWillStart(async () => {
            await this.fetchBookings();
        });

        onMounted(() => {
            this._clockHandle = window.setInterval(() => this._onTick(), REFRESH_INTERVAL);
            window.addEventListener("pointerdown", this._onActivity, { passive: true });
            window.addEventListener("keydown", this._onActivity, { passive: true });
            window.addEventListener("touchstart", this._onActivity, { passive: true });
            window.addEventListener("beforeinstallprompt", this._onInstallPrompt);
            this._subscribeBus();
        });

        onWillUnmount(() => {
            window.clearInterval(this._clockHandle);
            window.clearTimeout(this._idleHandle);
            window.clearTimeout(this._toastHandle);
            window.removeEventListener("pointerdown", this._onActivity);
            window.removeEventListener("keydown", this._onActivity);
            window.removeEventListener("touchstart", this._onActivity);
            window.removeEventListener("beforeinstallprompt", this._onInstallPrompt);
        });
    }

    _subscribeBus() {
        const channel = `room_booking#${this.props.accessToken}`;
        const prefix = `room#${this.props.roomId}`;
        this.busService.addChannel(channel);
        this.busService.subscribe(`${prefix}/booking/create`, (rows) =>
            this._mergeIncomingBookings(rows)
        );
        this.busService.subscribe(`${prefix}/booking/update`, (rows) =>
            this._mergeIncomingBookings(rows, { notifyIfEditing: true })
        );
        this.busService.subscribe(`${prefix}/booking/delete`, (rows) =>
            this._removeBookings(rows, { notifyIfEditing: true })
        );
        this.busService.subscribe(`${prefix}/reload`, (nextUrl) => {
            if (nextUrl && nextUrl !== window.location.href) {
                window.location.href = nextUrl;
            } else {
                window.location.reload();
            }
        });
        this.busService.start();
    }

    _showToast(message) {
        this.state.toastMessage = String(message);
        window.clearTimeout(this._toastHandle);
        this._toastHandle = window.setTimeout(() => {
            this.state.toastMessage = "";
        }, 4500);
        try {
            this.notification.add(message, { type: "warning" });
        } catch {
            // Standalone fallback banner above already displays the notice.
        }
    }

    _mergeIncomingBookings(rows, { notifyIfEditing = false } = {}) {
        const byId = new Map(this.state.bookings.map((entry) => [entry.id, { ...entry }]));
        const nowMs = this.state.nowMs;
        let editingImpacted = false;
        for (const raw of rows || []) {
            if (
                notifyIfEditing &&
                this.state.mode === "schedule" &&
                this.state.editingBooking?.id === raw.id
            ) {
                editingImpacted = true;
            }
            const parsed = hydrateBooking(raw);
            if (!parsed || parsed.stopMs <= nowMs) {
                byId.delete(raw.id);
            } else {
                byId.set(parsed.id, parsed);
            }
        }
        this.state.bookings = sortByStart([...byId.values()]);
        if (editingImpacted) {
            this.resetToMain();
            this._showToast(_t("The selected booking was modified on another screen."));
        }
    }

    _removeBookings(rows, { notifyIfEditing = false } = {}) {
        const dropIds = new Set((rows || []).map((entry) => entry.id));
        const editingDropped =
            notifyIfEditing &&
            this.state.mode === "schedule" &&
            this.state.editingBooking &&
            dropIds.has(this.state.editingBooking.id);
        this.state.bookings = this.state.bookings.filter((entry) => !dropIds.has(entry.id));
        if (
            this.state.confirmModal?.bookingId &&
            dropIds.has(this.state.confirmModal.bookingId)
        ) {
            this.state.confirmModal = null;
        }
        if (editingDropped) {
            this.resetToMain();
            this._showToast(_t("The selected booking was removed on another screen."));
        }
    }

    _onTick() {
        const nowMs = Date.now();
        this.state.nowMs = nowMs;
        if (this.state.bookings.some((item) => item.stopMs <= nowMs)) {
            this.state.bookings = this.state.bookings.filter((item) => item.stopMs > nowMs);
        }
    }

    _armInactivityTimer() {
        window.clearTimeout(this._idleHandle);
        if (this.state.mode !== "main") {
            this._idleHandle = window.setTimeout(() => this.resetToMain(), INACTIVITY_TIMEOUT);
        }
    }

    async fetchBookings() {
        const rows = await rpc(`/room/${this.props.accessToken}/get_existing_bookings`, {});
        const nowMs = this.state.nowMs;
        const hydrated = (rows || [])
            .map(hydrateBooking)
            .filter((item) => item && item.stopMs > nowMs);
        this.state.bookings = sortByStart(hydrated);
    }

    get renderedDescription() {
        return this.props.roomDescription ? markup(this.props.roomDescription) : "";
    }

    get currentBooking() {
        const nowMs = this.state.nowMs;
        return (
            this.state.bookings.find((item) => item.startMs <= nowMs && nowMs < item.stopMs) ||
            null
        );
    }

    get nextUpcomingBooking() {
        const nowMs = this.state.nowMs;
        return this.state.bookings.find((item) => item.startMs > nowMs) || null;
    }

    get quickDurationOptions() {
        const next = this.nextUpcomingBooking;
        const freeMinutes = next
            ? (next.startMs - this.state.nowMs) / 60000
            : Number.POSITIVE_INFINITY;
        return QUICK_DURATIONS.filter((opt) => opt.minutes <= freeMinutes).map((opt) => ({
            minutes: opt.minutes,
            label: opt.getLabel(),
        }));
    }

    get groupedBookings() {
        const todayIso = DateTime.fromMillis(this.state.nowMs).toISODate();
        const buckets = new Map();
        for (const item of this.state.bookings) {
            const start = DateTime.fromMillis(item.startMs);
            const stop = DateTime.fromMillis(item.stopMs);
            const key = start.toISODate();
            if (!buckets.has(key)) {
                buckets.set(key, {
                    key,
                    heading: key === todayIso ? _t("Today") : start.toFormat("EEEE, MMMM d, yyyy"),
                    entries: [],
                });
            }
            buckets.get(key).entries.push({
                raw: { ...item },
                id: item.id,
                name: item.name,
                startLabel: start.toLocaleString(DateTime.TIME_SIMPLE),
                stopLabel: stop.toLocaleString(DateTime.TIME_SIMPLE),
            });
        }
        return [...buckets.values()];
    }

    get stageBackgroundStyle() {
        const busy = Boolean(this.currentBooking);
        const hex = busy
            ? sanitizeHex(this.props.bookedBgColor, "#dd2d4a")
            : sanitizeHex(this.props.bookableBgColor, "#83c5be");
        const tint = `${hex}dd`;
        if (this.props.backgroundUrl) {
            return `background-image: linear-gradient(${tint}, ${tint}), url('${this.props.backgroundUrl}');`;
        }
        return `background-color: ${tint};`;
    }

    onQuickTitleInput(ev) {
        this.state.quickTitle = ev.target.value;
    }

    openQuickCreate() {
        this.state.quickTitle = "";
        this.state.editingBooking = null;
        this.state.mode = "quick";
        this._armInactivityTimer();
    }

    openScheduler(booking = null) {
        this.state.editingBooking = booking ? { ...booking } : null;
        this.state.mode = "schedule";
        this._armInactivityTimer();
    }

    resetToMain() {
        window.clearTimeout(this._idleHandle);
        this.state.mode = "main";
        this.state.quickTitle = "";
        this.state.editingBooking = null;
    }

    async onQuickBook(minutes) {
        if (this.state.submitting) {
            return;
        }
        const startMs = Date.now();
        const stopMs = startMs + minutes * 60000;
        const startUtc = toServerUtcString(startMs);
        const stopUtc = toServerUtcString(stopMs);
        const cleanTitle = this.state.quickTitle.trim() || _t("Public Booking");
        this.state.submitting = true;
        try {
            const newId = await rpc(`/room/${this.props.accessToken}/booking/create`, {
                name: cleanTitle,
                start_datetime: startUtc,
                stop_datetime: stopUtc,
            });
            this._mergeIncomingBookings([
                {
                    id: newId,
                    name: cleanTitle,
                    start_datetime: startUtc,
                    stop_datetime: stopUtc,
                },
            ]);
            this.resetToMain();
        } catch (err) {
            this._showToast(err?.data?.message || _t("Unable to reserve that time slot."));
        } finally {
            this.state.submitting = false;
        }
    }

    async onSaveScheduled({ name, startMs, stopMs }) {
        if (this.state.submitting) {
            return;
        }
        const cleanTitle = (name || "").trim() || _t("Public Booking");
        const editing = this.state.editingBooking;
        const startUtc = toServerUtcString(startMs);
        const stopUtc = toServerUtcString(stopMs);
        this.state.submitting = true;
        try {
            if (editing) {
                await rpc(`/room/${this.props.accessToken}/booking/${editing.id}/update`, {
                    name: cleanTitle,
                    start_datetime: startUtc,
                    stop_datetime: stopUtc,
                });
                this._mergeIncomingBookings([
                    {
                        id: editing.id,
                        name: cleanTitle,
                        start_datetime: startUtc,
                        stop_datetime: stopUtc,
                    },
                ]);
            } else {
                const newId = await rpc(`/room/${this.props.accessToken}/booking/create`, {
                    name: cleanTitle,
                    start_datetime: startUtc,
                    stop_datetime: stopUtc,
                });
                this._mergeIncomingBookings([
                    {
                        id: newId,
                        name: cleanTitle,
                        start_datetime: startUtc,
                        stop_datetime: stopUtc,
                    },
                ]);
            }
            this.resetToMain();
        } catch (err) {
            this._showToast(err?.data?.message || _t("Unable to save that meeting slot."));
        } finally {
            this.state.submitting = false;
        }
    }

    promptEndCurrentBooking() {
        const active = this.currentBooking;
        if (!active) {
            return;
        }
        this.state.confirmModal = {
            kind: "end",
            bookingId: active.id,
            title: _t("Confirmation"),
            body: _t("Do you want to release this room and finish the ongoing meeting now?"),
            confirmLabel: _t("End Booking"),
        };
    }

    promptDeleteBooking(booking) {
        this.state.confirmModal = {
            kind: "delete",
            bookingId: booking.id,
            title: _t("Confirmation"),
            body: _t("Do you want to permanently remove this reservation from the schedule?"),
            confirmLabel: _t("Delete"),
        };
    }

    closeConfirmModal() {
        this.state.confirmModal = null;
    }

    async executeConfirmModal() {
        const modal = this.state.confirmModal;
        if (!modal || this.state.submitting) {
            return;
        }
        this.state.submitting = true;
        try {
            if (modal.kind === "end") {
                const finish = toServerUtcString(Date.now());
                await rpc(`/room/${this.props.accessToken}/booking/${modal.bookingId}/update`, {
                    stop_datetime: finish,
                });
                this._removeBookings([{ id: modal.bookingId }]);
            } else {
                await rpc(`/room/${this.props.accessToken}/booking/${modal.bookingId}/delete`, {});
                this._removeBookings([{ id: modal.bookingId }]);
            }
            this.state.confirmModal = null;
        } catch (err) {
            this._showToast(err?.data?.message || _t("Action could not be completed."));
        } finally {
            this.state.submitting = false;
        }
    }

    async onInstallApp() {
        if (this.deferredInstallPrompt) {
            this.deferredInstallPrompt.prompt();
            await this.deferredInstallPrompt.userChoice;
            this.deferredInstallPrompt = null;
            this.dismissInstallBar();
        } else {
            this._showToast(_t("Use your browser menu to pin this display to your home screen."));
        }
    }

    dismissInstallBar() {
        this.state.installDismissed = true;
        try {
            window.localStorage?.setItem(this.dismissStorageKey, "1");
        } catch {
            // Ignore private-browsing storage restrictions.
        }
    }
}

appRegistry.category("public_components").add("room.room_booking_view", RoomBookingView);

whenReady(() => {
    const mountNode = document.getElementById("room_booking_root");
    if (!mountNode || mountNode.dataset.kioskMounted) {
        return;
    }
    mountNode.dataset.kioskMounted = "1";
    const propsPayload = JSON.parse(mountNode.getAttribute("props") || "{}");
    mountNode.replaceChildren();
    mountComponent(RoomBookingView, mountNode, { props: propsPayload });
});
