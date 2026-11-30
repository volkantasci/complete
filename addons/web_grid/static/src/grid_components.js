// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { formatFloat } from "@web/core/utils/numbers";
import { formatFloatFactor, formatFloatTime, formatInteger } from "@web/views/fields/formatters";
import { parseFloat as parseOdooFloat, parseFloatTime, parseInteger } from "@web/views/fields/parsers";

const gridComponents = registry.category("grid_components");

/**
 * Format hours float cleanly as Odoo 20 concise duration ("0h", "1h", "2h 30m", "-4h 30m").
 */
export function formatGridFloatTime(value, options = {}) {
    const num = Number(value || 0);
    if (Math.abs(num) < 1e-6) {
        return options.signed ? "0h" : "0h";
    }
    const sign = num < 0 ? "-" : options.signed ? "+" : "";
    const totalMin = Math.round(Math.abs(num) * 60);
    const hrs = Math.floor(totalMin / 60);
    const mins = totalMin % 60;
    if (hrs > 0 && mins > 0) {
        return `${sign}${hrs}h ${mins}m`;
    }
    if (hrs > 0) {
        return `${sign}${hrs}h`;
    }
    return `${sign}${mins}m`;
}

/**
 * Parse duration string ("2h 30m", "2:30", "2.5", "45m", "-1h", "0h 22m") to float hours.
 * Throws Error on unparseable input so grid cells reject invalid edits cleanly.
 */
export function parseGridFloatTime(rawText) {
    const text = String(rawText ?? "").trim();
    if (!text) {
        return 0;
    }
    try {
        const res = parseFloatTime(text);
        if (typeof res === "number" && Number.isFinite(res)) {
            return res;
        }
    } catch {
        // Fall through to flexible human duration parser
    }
    const sign = text.startsWith("-") ? -1 : 1;
    const body = text.replace(/^[-+]\s*/, "").trim();
    // Match "Xh Ym", "Xh", "Ym"
    const hmMatch = body.match(/^(?:(\d+(?:\.\d+)?)\s*h)?\s*(?:(\d+(?:\.\d+)?)\s*m)?$/i);
    if (hmMatch && (hmMatch[1] !== undefined || hmMatch[2] !== undefined)) {
        const hrs = hmMatch[1] ? parseFloat(hmMatch[1]) : 0;
        const mins = hmMatch[2] ? parseFloat(hmMatch[2]) : 0;
        return sign * (hrs + mins / 60);
    }
    // Match "HH:MM"
    const colonMatch = body.match(/^(\d+):(\d{1,2})$/);
    if (colonMatch) {
        return sign * (parseInt(colonMatch[1], 10) + parseInt(colonMatch[2], 10) / 60);
    }
    // Plain decimal hours
    if (/^\d+(?:[.,]\d+)?$/.test(body)) {
        return sign * parseFloat(body.replace(",", "."));
    }
    throw new Error(`Invalid duration: ${text}`);
}

export function formatGridFloatFactor(value, options = {}) {
    const factor = options.factor || 1;
    const scaled = Number(value || 0) * factor;
    if (Math.abs(scaled) < 1e-6) {
        return "0";
    }
    return formatFloat(scaled, { digits: [0, 2], trailingZeros: false });
}

export function parseGridFloatFactor(rawText, options = {}) {
    const text = String(rawText ?? "").trim();
    if (!text) {
        return 0;
    }
    const factor = options.factor || 1;
    let parsed;
    try {
        parsed = parseOdooFloat(text);
    } catch {
        parsed = Number(text.replace(",", "."));
    }
    if (!Number.isFinite(parsed)) {
        throw new Error(`Invalid number: ${text}`);
    }
    return parsed / factor;
}

export function getGridMeasureSpec(widgetName) {
    if (widgetName && gridComponents.contains(widgetName)) {
        return gridComponents.get(widgetName);
    }
    return gridComponents.get("float");
}

export function getGridRowSpec(widgetName) {
    if (widgetName && gridComponents.contains(widgetName)) {
        return gridComponents.get(widgetName);
    }
    return gridComponents.get("char");
}

// Register standard measure cell widgets
gridComponents.add("integer", {
    kind: "measure",
    formatter: (val) => formatInteger(Math.round(Number(val || 0))),
    parser: (raw) => {
        const t = String(raw ?? "").trim();
        if (!t) {
            return 0;
        }
        return parseInteger(t);
    },
});

gridComponents.add("float", {
    kind: "measure",
    formatter: (val) => {
        const n = Number(val || 0);
        if (Math.abs(n) < 1e-6) {
            return "0";
        }
        return formatFloat(n, { digits: [0, 2], trailingZeros: false });
    },
    parser: (raw) => {
        const t = String(raw ?? "").trim();
        if (!t) {
            return 0;
        }
        return parseOdooFloat(t);
    },
});

gridComponents.add("float_time", {
    kind: "measure",
    formatter: (val, opts = {}) => {
        if (opts.useOdooFormatter) {
            return formatFloatTime(val, opts);
        }
        return formatGridFloatTime(val, opts);
    },
    parser: (raw) => parseGridFloatTime(raw),
});

gridComponents.add("float_factor", {
    kind: "measure",
    formatter: (val, opts = {}) =>
        opts.useOdooFormatter ? formatFloatFactor(val, opts) : formatGridFloatFactor(val, opts),
    parser: (raw, opts = {}) => parseGridFloatFactor(raw, opts),
});

gridComponents.add("float_toggle", {
    kind: "measure",
    isToggle: true,
    toggleSteps: [0, 0.5, 1],
    formatter: (val, opts = {}) => formatGridFloatFactor(val, opts),
    parser: (raw, opts = {}) => parseGridFloatFactor(raw, opts),
});

// Register standard row & section label widgets
gridComponents.add("char", { kind: "row" });
gridComponents.add("selection", { kind: "row" });
gridComponents.add("many2one", { kind: "row", clickable: true });
