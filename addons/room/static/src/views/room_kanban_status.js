/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */
import { Component, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry as widgetRegistry } from "@web/core/registry";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

const { DateTime } = luxon;

function formatUntilMoment(dt) {
    if (!dt || !dt.isValid) {
        return "";
    }
    const local = dt.toLocal();
    const today = DateTime.local();
    if (local.hasSame(today, "day")) {
        return local.toLocaleString(DateTime.TIME_SIMPLE);
    }
    return local.toFormat("LLL d");
}

export class RoomKanbanStatus extends Component {
    static template = "room.RoomKanbanStatus";
    props = useProps({ ...standardWidgetProps });

    get isAvailable() {
        return Boolean(this.props.record.data.is_available);
    }

    get statusText() {
        const data = this.props.record.data;
        if (this.isAvailable) {
            const until = formatUntilMoment(data.next_booking_start);
            return until ? _t("Available Until %(time)s", { time: until }) : _t("Available");
        }
        const until = formatUntilMoment(data.active_booking_stop);
        return until ? _t("Busy Until %(time)s", { time: until }) : _t("Busy");
    }
}

export const roomKanbanStatusWidget = {
    component: RoomKanbanStatus,
    fieldDependencies: [
        { name: "is_available", type: "boolean" },
        { name: "next_booking_start", type: "datetime" },
        { name: "active_booking_stop", type: "datetime" },
    ],
};

widgetRegistry.category("view_widgets").add("room_kanban_status", roomKanbanStatusWidget);
