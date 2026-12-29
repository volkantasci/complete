// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { describe, expect, test } from "@odoo/hoot";

import {
    formatNumber,
    formatTargetValue,
} from "@helpdesk/components/helpdesk_team_target/helpdesk_team_target";
import { HelpdeskTicketAnalysisMixin, remapAnalysisDomain } from "@helpdesk/views/helpdesk_ticket_analysis/helpdesk_ticket_analysis_utils";

describe.current.tags("headless");

describe("R9 daily target formatting", () => {
    test("stored targets render without trailing zeros", () => {
        expect(formatTargetValue(5)).toBe("5");
        expect(formatTargetValue(5.5)).toBe("5.5");
        expect(formatTargetValue(4.25)).toBe("4.25");
    });

    test("percentage and rating variants keep their unit", () => {
        expect(formatTargetValue(85, { percentage: true })).toBe("85%");
        expect(formatTargetValue(87.5, { percentage: true })).toBe("87.5%");
        expect(formatTargetValue(4.5, { rating: true })).toBe("4.5 / 5");
        expect(formatTargetValue(4, { rating: true })).toBe("4 / 5");
    });

    test("number formatting never rounds the fractional part away", () => {
        expect(formatNumber(4.5)).toBe("4.5");
        expect(formatNumber(4.79)).toBe("4.79");
        expect(formatNumber(0)).toBe("0");
    });
});

describe("R11 analysis drill-down keeps the new-window flag", () => {
    function renderer(extra = {}) {
        const calls = [];
        const Base = class {
            constructor() {
                this.actionService = {
                    doAction(action, options) {
                        calls.push({ action, options });
                    },
                };
                this.model = { metaData: { title: "Tickets Analysis" } };
            }
        };
        const Mixin = HelpdeskTicketAnalysisMixin(Base);
        const instance = Object.assign(new Mixin(), extra);
        return { instance, calls };
    }

    test("plain click forwards newWindow=false and remaps the domain", () => {
        const { instance, calls } = renderer();
        instance.openView([["ticket_id", "=", 7], ["ticket_open_hours", ">", 2]], [], { foo: 1 }, false);
        expect(calls.length).toBe(1);
        expect(calls[0].options).toEqual({ newWindow: false, viewType: "list" });
        expect(calls[0].action.res_model).toBe("helpdesk.ticket");
        expect(calls[0].action.name).toBe("Tickets Analysis");
        expect(calls[0].action.target).toBe("current");
        expect(calls[0].action.domain).toEqual(["&", ["id", "=", 7], [1, "=", 1]]);
    });

    test("ctrl/cmd click forwards newWindow=true", () => {
        const { instance, calls } = renderer();
        instance.openView([["ticket_id", "in", [1, 2]]], [], {}, true);
        expect(calls[0].options.newWindow).toBe(true);
        expect(calls[0].action.domain).toEqual([["id", "in", [1, 2]]]);
    });

    test("report measure conditions are still stripped", () => {
        expect(
            remapAnalysisDomain([
                ["sla_status_failed", "=", true],
                ["rating_avg", ">", 3],
            ])
        ).toEqual(["&", [1, "=", 1], [1, "=", 1]]);
    });
});
