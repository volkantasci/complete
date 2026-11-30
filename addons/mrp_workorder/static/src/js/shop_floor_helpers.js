// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

const AVATAR_PALETTE = [
    "#714b67",
    "#017e84",
    "#d97706",
    "#2563eb",
    "#c92a2a",
    "#0f766e",
    "#6d28d9",
    "#b45309",
];

export function sfStorageKey(dbName, userId, suffix) {
    return `complete_sf_${dbName || "db"}_${userId || 0}_${suffix}`;
}

export function avatarColorFor(empId) {
    const idx = Math.abs(Number(empId || 0)) % AVATAR_PALETTE.length;
    return AVATAR_PALETTE[idx];
}

export function employeeInitials(name) {
    const parts = String(name || "?").trim().split(/\s+/).filter(Boolean);
    if (!parts.length) {
        return "?";
    }
    if (parts.length === 1) {
        return parts[0].slice(0, 1).toUpperCase();
    }
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

export function employeeAvatarUrl(empId) {
    return `/web/image/hr.employee.public/${empId}/avatar_128`;
}

export function formatTimerSeconds(totalSeconds) {
    const secs = Math.max(0, Math.floor(Number(totalSeconds) || 0));
    const hrs = Math.floor(secs / 3600);
    const mins = Math.floor((secs % 3600) / 60);
    const rem = secs % 60;
    const pad2 = (n) => String(n).padStart(2, "0");
    if (hrs > 0) {
        return `${hrs}h ${pad2(mins)}m ${pad2(rem)}s`;
    }
    return `${mins}m ${pad2(rem)}s`;
}

export function formatDurationMinutes(minutes) {
    const totalSecs = Math.max(0, Math.round((Number(minutes) || 0) * 60));
    return formatTimerSeconds(totalSecs);
}

/**
 * Parse human duration input like "12m 30s", "1h 5m", "15", "02:30", or "12.5" into minutes.
 * Returns null if unparseable; clamps negative values to 0.
 */
export function parseDurationToMinutes(rawText) {
    const s = String(rawText ?? "").trim();
    if (!s) {
        return null;
    }
    if (s.startsWith("-")) {
        return 0;
    }
    // Pure decimal number -> minutes
    if (/^\d+(?:\.\d+)?$/.test(s)) {
        return parseFloat(s);
    }
    // HH:MM:SS or MM:SS
    if (/^\d{1,3}:\d{1,2}(?::\d{1,2})?$/.test(s)) {
        const parts = s.split(":").map(Number);
        if (parts.length === 2) {
            return parts[0] + parts[1] / 60;
        }
        return parts[0] * 60 + parts[1] + parts[2] / 60;
    }
    // Tokenized form: 1h 12m 30s (at least one token must match and nothing stray left over)
    const tokenRe = /(\d+(?:\.\d+)?)\s*(h|hr|hrs|hour|hours|m|min|mins|minute|minutes|s|sec|secs|second|seconds)\b/gi;
    let totalMinutes = 0;
    let matchedAny = false;
    let remainder = s.replace(tokenRe, (_, val, unit) => {
        matchedAny = true;
        const num = parseFloat(val);
        const u = unit.toLowerCase();
        if (u.startsWith("h")) {
            totalMinutes += num * 60;
        } else if (u.startsWith("m")) {
            totalMinutes += num;
        } else {
            totalMinutes += num / 60;
        }
        return "";
    });
    if (!matchedAny || remainder.trim().length > 0) {
        return null;
    }
    return Math.max(0, totalMinutes);
}

export function formatQty(val) {
    const num = Number(val || 0);
    if (Number.isInteger(num)) {
        return String(num);
    }
    return String(Number(num.toFixed(2)));
}

export function formatLastSeen(isoStr, nowMs) {
    if (!isoStr) {
        return "Inactive";
    }
    const parsed = Date.parse(isoStr.replace(" ", "T") + "Z");
    if (Number.isNaN(parsed)) {
        return "Inactive";
    }
    const diffMin = Math.max(1, Math.floor((nowMs - parsed) / 60000));
    if (diffMin < 60) {
        return diffMin === 1 ? "Last seen 1 minute ago" : `Last seen ${diffMin} minutes ago`;
    }
    const hrs = Math.floor(diffMin / 60);
    if (hrs < 24) {
        return hrs === 1 ? "Last seen 1 hour ago" : `Last seen ${hrs} hours ago`;
    }
    return "Inactive";
}

/**
 * R3 sidebar sorting: active operators always above inactive.
 * Newly active operators move to top of active group; newly stopped move to top of inactive group.
 */
export function sortOperatorsR3(connectedList, prevOrder, prevActiveSet) {
    const rankMap = new Map();
    (prevOrder || []).forEach((id, idx) => rankMap.set(id, idx));

    const active = [];
    const inactive = [];
    for (const emp of connectedList) {
        const isActive = (emp.workcenters || []).length > 0;
        const wasActive = prevActiveSet ? prevActiveSet.has(emp.id) : isActive;
        const entry = {
            emp,
            promoted: isActive && !wasActive,
            demoted: !isActive && wasActive,
            prevIdx: rankMap.has(emp.id) ? rankMap.get(emp.id) : 100000,
        };
        if (isActive) {
            active.push(entry);
        } else {
            inactive.push(entry);
        }
    }

    active.sort((a, b) => {
        if (a.promoted !== b.promoted) {
            return a.promoted ? -1 : 1;
        }
        return a.prevIdx - b.prevIdx;
    });
    inactive.sort((a, b) => {
        if (a.demoted !== b.demoted) {
            return a.demoted ? -1 : 1;
        }
        return a.prevIdx - b.prevIdx;
    });
    return [...active, ...inactive].map((x) => x.emp);
}

export function isStandalonePwa() {
    try {
        return (
            window.location.href.includes("/scoped_app") &&
            (window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true)
        );
    } catch {
        return false;
    }
}
