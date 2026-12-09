/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */
import { Component, t, useProps } from "@odoo/owl";

function padTwo(value) {
    return String(Math.max(0, value)).padStart(2, "0");
}

export class RoomBookingRemainingTime extends Component {
    static template = "room.RoomBookingRemainingTime";
    props = useProps({
        nowMs: t.number(),
        stopMs: t.number(),
    });

    get countdownText() {
        const diffSec = Math.max(0, Math.floor((this.props.stopMs - this.props.nowMs) / 1000));
        const hours = Math.floor(diffSec / 3600);
        const minutes = Math.floor((diffSec % 3600) / 60);
        const seconds = diffSec % 60;
        return `${padTwo(hours)}:${padTwo(minutes)}:${padTwo(seconds)}`;
    }
}
