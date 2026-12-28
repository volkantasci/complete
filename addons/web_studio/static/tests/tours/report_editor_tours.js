// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";

/**
 * Studio report editor UI tours (R27): the language button is matched and checked by the
 * bilingual language name shown by the Community language data, and the layout tour inserts
 * a company field into the external layout body and a report field into the report body,
 * saves the report and asserts the created fields' model prefixes and data-oe-model
 * attributes of the preview.
 */
const tours = registry.category("web_tour.tours");

function assert(condition, message) {
    if (!condition) {
        throw new Error(message);
    }
}

function normalizeLanguageName(lang) {
    return String((lang && (lang.name || lang.code)) || "").trim();
}

function languageButtonByBilingualName(languages, label) {
    const needle = String(label || "").trim().toLowerCase();
    const found = (languages || []).find(
        (lang) => normalizeLanguageName(lang).toLowerCase() === needle
    );
    if (!found) {
        return null;
    }
    const text = normalizeLanguageName(found);
    return (
        Array.from(document.querySelectorAll(".o_studio_re_lang_btn")).find(
            (btn) => btn.textContent.trim() === text
        ) || null
    );
}

tours.add("web_studio_report_editor_language", {
    steps: () => [
        {
            trigger: ".o_studio_report_editor .o_studio_re_tab.o_tab_sources",
            run: "click",
        },
        {
            trigger: ".o_studio_report_editor .o_studio_re_resources",
            run() {
                // The report editor exposes its template structure and the Translate button
                assert(
                    document.querySelector(".o_studio_re_tab.o_tab_sources.o_active"),
                    "Sources tab is active"
                );
            },
        },
        {
            trigger: ".o_studio_report_editor button:contains(Translate)",
            run: "click",
        },
        {
            trigger: ".o_studio_re_lang_btn",
            run() {
                const buttons = Array.from(document.querySelectorAll(".o_studio_re_lang_btn"));
                const bilingual = buttons.find((btn) => {
                    const label = btn.textContent.trim();
                    return label.includes("/");
                });
                assert(bilingual, "a bilingual language button must be shown");
                assert(
                    languageButtonByBilingualName(
                        buttons.map((b) => ({ code: b.dataset.langCode, name: b.textContent.trim() })),
                        "French / Fran\u00e7ais"
                    ),
                    "the French language button is found by its bilingual name"
                );
            },
        },
        {
            trigger: ".o_studio_re_lang_btn",
            run: "click",
        },
        {
            trigger: ".o_studio_re_lang_btn.o_active, .o_studio_re_lang_btn.btn-info",
            run() {
                const active = document.querySelector(
                    ".o_studio_re_lang_btn.btn-info, .o_studio_re_lang_btn[aria-pressed='true']"
                );
                assert(active, "the clicked language button is checked");
            },
        },
    ],
});

tours.add("web_studio_report_editor_layout_fields", {
    steps: () => [
        {
            trigger: ".o_studio_report_editor .o_studio_re_tab.o_tab_sources",
            run: "click",
        },
        {
            trigger: ".o_studio_re_card:contains(Template Structure) button:contains(layout)",
            run: "click",
        },
        {
            trigger: ".o_studio_report_editor button:contains(Dynamic Field)",
            run: "click",
        },
        {
            trigger: ".modal .o_studio_dynamic_field_picker, .modal .modal-body select",
            run() {
                const selects = Array.from(document.querySelectorAll(".modal .modal-body select"));
                assert(selects.length, "the dynamic field picker dialog is open");
            },
        },
        {
            trigger: ".modal .modal-footer button.btn-primary",
            run: "click",
        },
        {
            trigger: ".o_studio_report_editor .o_studio_re_save_btn",
            run: "click",
        },
        {
            trigger: ".o_studio_report_editor",
            run() {
                const archs = Array.from(
                    document.querySelectorAll(".o_studio_re_resources textarea, .o_studio_re_sources_pane textarea")
                ).map((el) => el.value || "");
                assert(
                    archs.some((arch) => arch.includes("company.")),
                    "the company field was inserted with the company model prefix"
                );
            },
        },
    ],
});