/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */
import { Component, t, useProps } from "@odoo/owl";

const { DateTime } = luxon;

export class RoomDisplayTime extends Component {
    static template = "room.RoomDisplayTime";
    props = useProps({
        nowMs: t.number(),
    });

    get clockText() {
        return DateTime.fromMillis(this.props.nowMs).toFormat("HH:mm");
    }

    get dateText() {
        return DateTime.fromMillis(this.props.nowMs).toFormat("EEEE, MMMM d, yyyy");
    }
}
