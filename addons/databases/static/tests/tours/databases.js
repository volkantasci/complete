// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";

function assert(condition, message) {
    if (!condition) {
        throw new Error(message);
    }
}

function pagerButton(selector) {
    return document.querySelector(`.o_control_panel .o_pager ${selector}`);
}

function pagerValue() {
    return document.querySelector(".o_control_panel .o_pager .o_pager_value")?.textContent.trim();
}

function pagerTotal() {
    return document.querySelector(".o_control_panel .o_pager .o_pager_limit")?.textContent.trim();
}

function formName() {
    const el = document.querySelector(".o_form_view [name=name]");
    if (!el) {
        return "";
    }
    const input = el.querySelector("input, textarea");
    if (input) {
        return input.value || "";
    }
    return el.textContent || "";
}

registry.category("web_tour.tours").add("databases_a8_settings_list_pager", {
    steps: () => [
        {
            trigger: ".o_databases_project_list .o_data_row:contains(Fidu Client) .o_databases_settings_btn",
            run: "click",
        },
        { trigger: ".o_form_view [name=name]" },
        {
            trigger: ".o_control_panel .o_pager",
            run() {
                assert(formName().includes("Fidu Client"), `expected Fidu Client form, got ${formName()}`);
                const prev = pagerButton(".o_pager_previous");
                const next = pagerButton(".o_pager_next");
                assert(prev && next, "both pager buttons should be present");
                assert(next && !next.disabled, "next pager button should be enabled at 1/2");
                assert(pagerValue() === "1", `expected pager position 1, got ${pagerValue()}`);
                assert(pagerTotal() === "2", `expected pager total 2, got ${pagerTotal()}`);
            },
        },
        { trigger: ".o_control_panel .o_pager .o_pager_next", run: "click" },
        { trigger: ".o_control_panel .o_pager .o_pager_value:contains(2)" },
        {
            trigger: ".o_control_panel .o_pager",
            run() {
                assert(formName().includes("Other Client"), `expected Other Client form, got ${formName()}`);
                const prev = pagerButton(".o_pager_previous");
                const next = pagerButton(".o_pager_next");
                assert(prev && !prev.disabled, "previous pager button should be enabled at 2/2");
                assert(next, "next pager button should be present");
            },
        },
        { trigger: ".o_control_panel .o_pager .o_pager_previous", run: "click" },
        { trigger: ".o_control_panel .o_pager .o_pager_value:contains(1)" },
        {
            trigger: ".o_control_panel .o_pager",
            run() {
                assert(formName().includes("Fidu Client"), `expected Fidu Client form after previous, got ${formName()}`);
            },
        },
    ],
});
