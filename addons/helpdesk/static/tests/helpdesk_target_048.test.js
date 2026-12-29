// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { describe, expect, test } from "@odoo/hoot";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { click, queryOne } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { mountWithCleanup } from "@web/../tests/web_test_helpers";

import { HelpdeskTeamTarget } from "@helpdesk/components/helpdesk_team_target/helpdesk_team_target";
import { HelpdeskSlaMany2ManyTagsField } from "@helpdesk/fields/helpdesk_sla_many2many_tags/helpdesk_sla_many2many_tags";

describe.current.tags("desktop");

defineMailModels();

describe("R9 daily target cell", () => {
    test("shows data-hotkey outside demo mode and hides it in demo mode", async () => {
        await mountWithCleanup(HelpdeskTeamTarget, {
            props: {
                value: 5,
                hotkey: "v",
                update: () => {},
            },
        });
        expect(".o_helpdesk_target_cell").toHaveAttribute("data-hotkey", "v");
        expect(".o_helpdesk_target_cell").toHaveText("5");
    });

    test("demo mode exposes no hotkey and renders the rating format", async () => {
        await mountWithCleanup(HelpdeskTeamTarget, {
            props: {
                value: 4.5,
                rating: true,
                hotkey: "w",
                showDemo: true,
                demoClass: "o_helpdesk_target_demo",
                update: () => {},
            },
        });
        expect(".o_helpdesk_target_cell").not.toHaveAttribute("data-hotkey");
        expect(".o_helpdesk_target_cell").toHaveClass("o_helpdesk_target_demo");
        expect(".o_helpdesk_target_cell").toHaveText("4.5 / 5");
    });

    test("editing writes the entered value through the update callback", async () => {
        const updates = [];
        await mountWithCleanup(HelpdeskTeamTarget, {
            props: {
                value: 5,
                percentage: true,
                hotkey: "x",
                update: (val) => updates.push(val),
            },
        });
        await click(".o_helpdesk_target_cell");
        await animationFrame();
        expect(".o_helpdesk_target_input").toHaveValue("5%");
        const input = queryOne(".o_helpdesk_target_input");
        input.focus();
        input.value = "87.5";
        input.dispatchEvent(new Event("input", { bubbles: true }));
        input.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
        await animationFrame();
        expect(updates).toEqual([87.5]);
        expect(".o_helpdesk_target_cell").toHaveText("5%");
    });

    test("invalid target shows a danger notification and writes nothing", async () => {
        const updates = [];
        await mountWithCleanup(HelpdeskTeamTarget, {
            props: {
                value: 4.5,
                rating: true,
                hotkey: "w",
                update: (val) => updates.push(val),
            },
        });
        await click(".o_helpdesk_target_cell");
        await animationFrame();
        const input = queryOne(".o_helpdesk_target_input");
        input.focus();
        input.value = "6";
        input.dispatchEvent(new Event("input", { bubbles: true }));
        input.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
        await animationFrame();
        expect(updates).toEqual([]);
        expect(".o_notification").toHaveCount(1);
        expect(".o_notification_bar").toHaveClass("bg-danger");
    });
});

describe("R10 SLA status tag colour", () => {
    test("passes the recorded colour to the badge tag", () => {
        const field = Object.create(HelpdeskSlaMany2ManyTagsField.prototype);
        field.props = {
            colorField: "color",
            color: 0,
        };
        const record = { data: { color: 10 } };
        expect(field.tagColor(record)).toBe(10);
        field.props.color = 3;
        expect(field.tagColor({ data: {} })).toBe(3);
        field.props.colorField = "custom_color";
        expect(field.tagColor({ data: { custom_color: 7 } })).toBe(7);
    });
});
