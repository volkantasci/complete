// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

/**
 * Pure utility functions supporting Shop Floor keyboard PIN entry,
 * card ordering stability (R1), and barcode scan command routing.
 */

export function applyStableCardOrder(items, orderCache, pinnedId = null) {
    const byId = new Map(items.map((item) => [item.id, item]));
    const result = [];
    const seen = new Set();

    if (pinnedId && byId.has(pinnedId)) {
        result.push(byId.get(pinnedId));
        seen.add(pinnedId);
    }

    for (const cachedId of orderCache || []) {
        if (!seen.has(cachedId) && byId.has(cachedId)) {
            result.push(byId.get(cachedId));
            seen.add(cachedId);
        }
    }

    for (const item of items) {
        if (!seen.has(item.id)) {
            result.push(item);
            seen.add(item.id);
        }
    }

    return result;
}

export function stripHtmlToText(html) {
    if (!html) {
        return "";
    }
    const div = document.createElement("div");
    div.innerHTML = String(html);
    return (div.textContent || div.innerText || "").trim();
}

export function plainTextToHtml(text) {
    const trimmed = String(text || "").trim();
    if (!trimmed) {
        return "";
    }
    const escaped = trimmed
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;");
    return `<p>${escaped.replace(/\n/g, "<br/>")}</p>`;
}

export function handlePinKeyboardEvent(ev, handlers) {
    if (/^[0-9]$/.test(ev.key)) {
        ev.preventDefault();
        handlers.onDigit(ev.key);
    } else if (ev.key === "Backspace") {
        ev.preventDefault();
        handlers.onBackspace();
    } else if (ev.key === "Delete") {
        ev.preventDefault();
        handlers.onClear();
    } else if (ev.key === "Enter") {
        ev.preventDefault();
        handlers.onSubmit();
    } else if (ev.key === "Escape") {
        ev.preventDefault();
        handlers.onClose();
    }
}
