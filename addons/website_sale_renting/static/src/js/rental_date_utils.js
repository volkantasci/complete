// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

const pad2 = (num) => String(num).padStart(2, "0");

/**
 * Parse an Odoo naive UTC string ("YYYY-MM-DD HH:MM:SS" or ISO) into a Date object.
 */
export function parseUtcString(raw) {
    if (!raw) {
        return null;
    }
    const normalized = String(raw).trim().replace(" ", "T");
    const withZone = /([zZ]|[+-]\d{2}:\d{2})$/.test(normalized) ? normalized : `${normalized}Z`;
    const parsed = new Date(withZone);
    return Number.isNaN(parsed.getTime()) ? null : parsed;
}

/**
 * Extract local calendar parts {year, month, day, hour, minute} for a Date in `timeZone`.
 */
export function getZonedParts(dateObj, timeZone = "UTC") {
    const fmt = new Intl.DateTimeFormat("en-US", {
        timeZone: timeZone || "UTC",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        hourCycle: "h23",
    });
    const map = {};
    for (const part of fmt.formatToParts(dateObj)) {
        if (part.type !== "literal") {
            map[part.type] = parseInt(part.value, 10);
        }
    }
    return {
        year: map.year,
        month: map.month,
        day: map.day,
        hour: map.hour === 24 ? 0 : map.hour,
        minute: map.minute,
    };
}

/**
 * Convert a wall-clock timestamp in `timeZone` back to an Odoo naive UTC datetime string.
 */
export function zonedToUtcString(isoDay, hour, minute, timeZone = "UTC") {
    const [year, month, day] = isoDay.split("-").map((v) => parseInt(v, 10));
    const guessMs = Date.UTC(year, month - 1, day, hour, minute, 0);
    const offsetAt = (ms) => {
        const p = getZonedParts(new Date(ms), timeZone);
        const asUtc = Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, 0);
        return asUtc - ms;
    };
    let resolved = guessMs - offsetAt(guessMs);
    resolved = guessMs - offsetAt(resolved);
    const out = new Date(resolved);
    return (
        `${out.getUTCFullYear()}-${pad2(out.getUTCMonth() + 1)}-${pad2(out.getUTCDate())} ` +
        `${pad2(out.getUTCHours())}:${pad2(out.getUTCMinutes())}:00`
    );
}

export function isoFromParts(parts) {
    return `${parts.year}-${pad2(parts.month)}-${pad2(parts.day)}`;
}

export function formatDisplayDay(isoDay) {
    if (!isoDay) {
        return "";
    }
    const [year, month, day] = isoDay.split("-");
    return `${month}/${day}/${year}`;
}

/**
 * Parse user-typed MM/DD/YYYY or YYYY-MM-DD into YYYY-MM-DD (or null).
 */
export function parseDisplayDay(text) {
    const cleaned = String(text || "").trim();
    if (!cleaned) {
        return null;
    }
    let match = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(cleaned);
    if (match) {
        const [, y, m, d] = match.map((v) => parseInt(v, 10));
        return validateIsoDay(y, m, d);
    }
    match = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(cleaned);
    if (match) {
        const [, m, d, y] = match.map((v) => parseInt(v, 10));
        return validateIsoDay(y, m, d);
    }
    return null;
}

function validateIsoDay(year, month, day) {
    if (month < 1 || month > 12 || day < 1 || day > 31) {
        return null;
    }
    const probe = new Date(Date.UTC(year, month - 1, day));
    if (
        probe.getUTCFullYear() !== year ||
        probe.getUTCMonth() + 1 !== month ||
        probe.getUTCDate() !== day
    ) {
        return null;
    }
    return `${year}-${pad2(month)}-${pad2(day)}`;
}

export function floatHourToHM(floatVal) {
    const raw = parseFloat(floatVal || 0) || 0;
    let hour = Math.floor(raw);
    let minute = Math.round((raw - hour) * 60);
    if (minute >= 60) {
        hour += 1;
        minute = 0;
    }
    return { hour: Math.max(0, Math.min(23, hour)), minute };
}

export function formatSlotLabel(hour, minute) {
    const suffix = hour >= 12 ? "pm" : "am";
    const h12 = hour % 12 || 12;
    return `${h12}:${pad2(minute)}${suffix}`;
}

export function slotKey(hour, minute) {
    return `${pad2(hour)}:${pad2(minute)}`;
}

export function parseSlotKey(key) {
    const [h, m] = String(key || "00:00")
        .split(":")
        .map((v) => parseInt(v, 10));
    return { hour: Number.isNaN(h) ? 0 : h, minute: Number.isNaN(m) ? 0 : m };
}

export function tzOffsetsDiffer(websiteTz) {
    try {
        const browserTz = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
        const now = new Date();
        const a = getZonedParts(now, websiteTz || "UTC");
        const b = getZonedParts(now, browserTz);
        return (
            Date.UTC(a.year, a.month - 1, a.day, a.hour, a.minute) !==
            Date.UTC(b.year, b.month - 1, b.day, b.hour, b.minute)
        );
    } catch {
        return false;
    }
}

export function revealTimezoneMismatchHints(rootEl) {
    const nodes = rootEl.querySelectorAll(".o_rental_tz_hint, .o_rental_tz_name");
    for (const node of nodes) {
        if (tzOffsetsDiffer(node.dataset.websiteTz)) {
            node.classList.remove("d-none");
        }
    }
}
