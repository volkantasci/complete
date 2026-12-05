// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, signal, t, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { toLocaleDateTimeString } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

export class AppointmentBookingGanttPopover extends Component {
    static template = "appointment.AppointmentBookingGanttPopover";

    props = useProps({
        close: t.function(),
        model: t.object(),
        archInfo: t.object(),
        record: t.object(),
        editor: t.object().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.busy = signal(false);
    }

    get raw() {
        return this.props.record.raw || {};
    }

    get status() {
        return this.raw.appointment_status || "booked";
    }

    get canEdit() {
        return Boolean(this.raw.appointment_fields_can_edit !== false && this.props.archInfo.canEdit);
    }

    get formattedStart() {
        return this.props.record.start ? toLocaleDateTimeString(this.props.record.start) : "";
    }

    get formattedStop() {
        return this.props.record.stop ? toLocaleDateTimeString(this.props.record.stop) : "";
    }

    get statusLabel() {
        const labels = {
            request: _t("Request"),
            booked: _t("Booked"),
            attended: _t("Checked-In"),
            no_show: _t("No Show"),
            cancelled: _t("Cancelled"),
        };
        return labels[this.status] || _t("Booked");
    }

    get statusBadgeClass() {
        const map = {
            request: "text-bg-info",
            booked: "text-bg-primary",
            attended: "text-bg-success",
            no_show: "text-bg-warning",
            cancelled: "text-bg-danger",
        };
        return map[this.status] || "text-bg-secondary";
    }

    async onSetStatus(methodName) {
        if (this.busy()) {
            return;
        }
        this.busy.set(true);
        try {
            await this.orm.call("calendar.event", methodName, [[this.props.record.resId]]);
            this.props.close();
            if (!this.props.model.disposed) {
                await this.props.model.reload();
            }
        } finally {
            this.busy.set(false);
        }
    }

    onSetBooked() {
        return this.onSetStatus("action_set_appointment_booked");
    }

    onSetAttended() {
        return this.onSetStatus("action_set_appointment_attended");
    }

    onSetNoShow() {
        return this.onSetStatus("action_set_appointment_no_show");
    }

    onEdit() {
        this.props.close();
        this.props.editor?.openRecord(this.props.record.resId);
    }

    async onDelete() {
        if (this.busy()) {
            return;
        }
        this.busy.set(true);
        try {
            await this.orm.call("calendar.event", "action_set_appointment_cancelled", [
                [this.props.record.resId],
            ]);
            this.props.close();
            if (!this.props.model.disposed) {
                await this.props.model.reload();
            }
        } finally {
            this.busy.set(false);
        }
    }

    async onCopyVideoUrl() {
        const url = this.raw.videocall_redirection;
        if (!url) {
            return;
        }
        try {
            await browser.navigator.clipboard.writeText(url);
        } catch {
            // Clipboard unavailable in restricted contexts
        }
        this.notification.add(_t("Meeting link copied to clipboard!"), { type: "success" });
    }
}
