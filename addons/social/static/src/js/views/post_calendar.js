/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { serializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { CalendarCommonRenderer } from "@web/views/calendar/calendar_common/calendar_common_renderer";
import { CalendarController } from "@web/views/calendar/calendar_controller";
import { CalendarModel } from "@web/views/calendar/calendar_model";
import { CalendarRenderer } from "@web/views/calendar/calendar_renderer";
import { calendarView } from "@web/views/calendar/calendar_view";
import { CalendarYearRenderer } from "@web/views/calendar/calendar_year/calendar_year_renderer";

const { DateTime } = luxon;

export class CompletePostCalendarController extends CalendarController {
    setup() {
        super.setup();
        this.notification = useService("notification");
    }

    createRecord(record) {
        if (record?.start) {
            const now = DateTime.now();
            const isPast = record.isAllDay
                ? record.start.startOf("day") < now.startOf("day")
                : record.start < now;
            if (isPast) {
                this.notification.add(
                    _t("You cannot schedule a post in the past. Please choose a future date."),
                    { type: "warning" }
                );
                return;
            }
        }
        return super.createRecord(record);
    }
}

export class CompletePostCalendarModel extends CalendarModel {
    makeContextDefaults(rawRecord) {
        const defaults = super.makeContextDefaults(rawRecord);
        const now = DateTime.now();
        let targetDate = null;
        if (rawRecord?.min_calendar_date) {
            const parsed = DateTime.fromSQL(rawRecord.min_calendar_date, { zone: "utc" }).toLocal();
            if (parsed.isValid) {
                if (parsed.hasSame(now, "day") && parsed < now) {
                    targetDate = now.plus({ hours: 1 });
                } else if (parsed.hasSame(now, "day") && parsed.hour === 0 && parsed.minute === 0) {
                    targetDate = now.plus({ hours: 1 });
                } else {
                    targetDate = parsed;
                }
            }
        }
        if (targetDate) {
            defaults.default_scheduled_date = serializeDateTime(targetDate);
            Reflect.deleteProperty(defaults, "default_min_calendar_date");
            Reflect.deleteProperty(defaults, "default_max_calendar_date");
        }
        return defaults;
    }
}

export class CompletePostCommonRenderer extends CalendarCommonRenderer {
    static eventTemplate = "social.SocialPostCalendarEvent";

    eventClassNames(arg) {
        const classes = super.eventClassNames(arg);
        const record = this.props.model.records[arg.event.id];
        const raw = record?.rawRecord;
        classes.push("o_social_cal_event");
        if (raw) {
            if (raw.has_post_errors) {
                classes.push("o_social_cal_failed");
            } else if (raw.state === "posted") {
                classes.push("o_social_cal_posted");
            } else if (raw.state === "scheduled" || raw.state === "posting") {
                classes.push("o_social_cal_scheduled");
            } else {
                classes.push("o_social_cal_draft");
            }
        }
        return classes;
    }
}

export class CompletePostCalendarYearRenderer extends CalendarYearRenderer {}

export class CompletePostCalendarRenderer extends CalendarRenderer {
    static components = Object.assign({}, CalendarRenderer.components, {
        month: CompletePostCommonRenderer,
        week: CompletePostCommonRenderer,
        day: CompletePostCommonRenderer,
        year: CompletePostCalendarYearRenderer,
    });
}

const socialCalendarDefinition = Object.assign({}, calendarView, {
    Renderer: CompletePostCalendarRenderer,
    Controller: CompletePostCalendarController,
    Model: CompletePostCalendarModel,
});

export const socialPostCalendarView = socialCalendarDefinition;

registry.category("views").add("social_post_calendar", socialPostCalendarView);
