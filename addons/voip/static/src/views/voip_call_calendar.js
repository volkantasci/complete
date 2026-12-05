// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { calendarView } from "@web/views/calendar/calendar_view";
import { CalendarRenderer } from "@web/views/calendar/calendar_renderer";
import { CalendarCommonRenderer } from "@web/views/calendar/calendar_common/calendar_common_renderer";
import { CalendarCommonPopover } from "@web/views/calendar/calendar_common/calendar_common_popover";
import { formatVoipDuration } from "../core/voip_utils";

export class VoipCallCalendarPopover extends CalendarCommonPopover {
    computeDateTimeAndDuration() {
        super.computeDateTimeAndDuration();
        const rawDur = this.props.record.rawRecord?.duration;
        if (typeof rawDur === "number" && rawDur > 0) {
            this.timeDuration = formatVoipDuration(rawDur);
        }
    }
}

export class VoipCallCalendarCommonRenderer extends CalendarCommonRenderer {
    static components = {
        ...CalendarCommonRenderer.components,
        Popover: VoipCallCalendarPopover,
    };
}

export class VoipCallCalendarRenderer extends CalendarRenderer {
    static components = {
        ...CalendarRenderer.components,
        day: VoipCallCalendarCommonRenderer,
        week: VoipCallCalendarCommonRenderer,
        month: VoipCallCalendarCommonRenderer,
    };
}

export const voipCallCalendarView = {
    ...calendarView,
    Renderer: VoipCallCalendarRenderer,
};

registry.category("views").add("voip_call_calendar", voipCallCalendarView);
