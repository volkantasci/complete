// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { timelineView } from "@web_gantt/timeline_view";
import {
    AppointmentBookingGanttController,
    AppointmentBookingGanttRenderer,
} from "./appointment_booking_gantt_controller";

export const appointmentBookingGanttView = {
    ...timelineView,
    Controller: AppointmentBookingGanttController,
    Renderer: AppointmentBookingGanttRenderer,
    props: (genericProps, view) => {
        const props = timelineView.props(genericProps, view);
        return {
            ...props,
            className: [props.className, "o_appointment_booking_gantt"].filter(Boolean).join(" "),
        };
    },
};

registry.category("views").add("appointment_booking_gantt", appointmentBookingGanttView);
