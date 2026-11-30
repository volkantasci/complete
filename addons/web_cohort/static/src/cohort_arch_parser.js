// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { exprToBoolean } from "@web/core/utils/strings";
import { visitXML } from "@web/core/utils/xml";

export const COHORT_INTERVAL_OPTIONS = [
    { key: "day", label: _t("Day") },
    { key: "week", label: _t("Week") },
    { key: "month", label: _t("Month") },
    { key: "quarter", label: _t("Quarter") },
    { key: "year", label: _t("Year") },
];

const VALID_MODES = new Set(["retention", "churn"]);
const VALID_TIMELINES = new Set(["forward", "backward"]);
const VALID_INTERVALS = new Set(COHORT_INTERVAL_OPTIONS.map((i) => i.key));

export class CompleteCohortArchParser {
    parse(xmlDoc, fields = {}) {
        const result = {
            title: _t("Untitled"),
            dateStart: "",
            dateStop: "",
            mode: "retention",
            timeline: "forward",
            interval: "day",
            measure: "__count",
            disableLinking: false,
            useSampleModel: false,
            fieldAttrs: {},
            widgets: {},
        };

        visitXML(xmlDoc, (node) => {
            if (node.tagName === "cohort") {
                const title = node.getAttribute("string");
                if (title) {
                    result.title = title;
                }
                const dateStart = node.getAttribute("date_start");
                const dateStop = node.getAttribute("date_stop");
                if (!dateStart) {
                    throw new Error(
                        _t("Cohort view requires a 'date_start' attribute on its root element.")
                    );
                }
                if (!dateStop) {
                    throw new Error(
                        _t("Cohort view requires a 'date_stop' attribute on its root element.")
                    );
                }
                result.dateStart = dateStart;
                result.dateStop = dateStop;

                const mode = node.getAttribute("mode");
                if (mode) {
                    if (!VALID_MODES.has(mode)) {
                        throw new Error(
                            _t(
                                "Invalid cohort mode '%s'. Expected 'retention' or 'churn'.",
                                mode
                            )
                        );
                    }
                    result.mode = mode;
                }

                const timeline = node.getAttribute("timeline");
                if (timeline) {
                    if (!VALID_TIMELINES.has(timeline)) {
                        throw new Error(
                            _t(
                                "Invalid cohort timeline '%s'. Expected 'forward' or 'backward'.",
                                timeline
                            )
                        );
                    }
                    result.timeline = timeline;
                }

                const interval = node.getAttribute("interval");
                if (interval) {
                    if (!VALID_INTERVALS.has(interval)) {
                        throw new Error(
                            _t(
                                "Invalid cohort interval '%s'. Expected day, week, month, quarter, or year.",
                                interval
                            )
                        );
                    }
                    result.interval = interval;
                }

                const measure = node.getAttribute("measure");
                if (measure) {
                    result.measure = measure;
                }

                result.disableLinking = exprToBoolean(node.getAttribute("disable_linking"));
                result.useSampleModel = exprToBoolean(node.getAttribute("sample"));
            } else if (node.tagName === "field") {
                const fname = node.getAttribute("name");
                if (!fname) {
                    return;
                }
                const attrs = result.fieldAttrs[fname] || {};
                const customLabel = node.getAttribute("string");
                if (customLabel) {
                    attrs.string = customLabel;
                }
                const inv = node.getAttribute("invisible");
                if (inv === "1" || inv === "True" || inv === "true") {
                    attrs.isInvisible = true;
                }
                const widget = node.getAttribute("widget");
                if (widget) {
                    attrs.widget = widget;
                    result.widgets[fname] = widget;
                }
                result.fieldAttrs[fname] = attrs;
            }
        });

        // Resolve start/stop human labels from model fields if available
        const startRoot = result.dateStart.split(".")[0];
        const stopRoot = result.dateStop.split(".")[0];
        result.dateStartString =
            (result.fieldAttrs[result.dateStart] && result.fieldAttrs[result.dateStart].string) ||
            (fields[startRoot] && fields[startRoot].string) ||
            result.dateStart;
        result.dateStopString =
            (result.fieldAttrs[result.dateStop] && result.fieldAttrs[result.dateStop].string) ||
            (fields[stopRoot] && fields[stopRoot].string) ||
            result.dateStop;

        return result;
    }
}
