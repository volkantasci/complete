// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { deserializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";

const { DateTime } = luxon;

const T9_CHAR_MAP = {
    a: "2", b: "2", c: "2",
    d: "3", e: "3", f: "3",
    g: "4", h: "4", i: "4",
    j: "5", k: "5", l: "5",
    m: "6", n: "6", o: "6",
    p: "7", q: "7", r: "7", s: "7",
    t: "8", u: "8", v: "8",
    w: "9", x: "9", y: "9", z: "9",
};

const DTMF_FREQS = {
    1: [697, 1209], 2: [697, 1336], 3: [697, 1477],
    4: [770, 1209], 5: [770, 1336], 6: [770, 1477],
    7: [852, 1209], 8: [852, 1336], 9: [852, 1477],
    "*": [941, 1209], 0: [941, 1336], "#": [941, 1477],
};

let sharedAudioCtx = null;

export function playDtmfTone(key) {
    const pair = DTMF_FREQS[String(key)];
    if (!pair) {
        return;
    }
    try {
        const AudioCtx = window.AudioContext || window.webkitAudioContext;
        if (!AudioCtx) {
            return;
        }
        if (!sharedAudioCtx) {
            sharedAudioCtx = new AudioCtx();
        }
        const now = sharedAudioCtx.currentTime;
        const gain = sharedAudioCtx.createGain();
        gain.gain.setValueAtTime(0.08, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.14);
        gain.connect(sharedAudioCtx.destination);
        for (const freq of pair) {
            const osc = sharedAudioCtx.createOscillator();
            osc.type = "sine";
            osc.frequency.setValueAtTime(freq, now);
            osc.connect(gain);
            osc.start(now);
            osc.stop(now + 0.15);
        }
    } catch {
        // Ignore audio context autoplay restrictions
    }
}

/**
 * R62.3: resolve the contact used by the softphone action list. The call
 * partner wins, then the activity partner, then the explicit contact.
 */
export function resolveActionContact(callPartner, activityPartner, explicitContact) {
    return callPartner || activityPartner || explicitContact || null;
}

/**
 * R62.3: build the softphone action list. View activity details is offered
 * whenever an activity is present, not only on the activities tab.
 */
export function buildCallActionItems({ hasPartner = false, hasEmail = false, hasActivity = false, hasCall = false } = {}) {
    const items = [];
    if (hasCall) {
        items.push({ key: "call_details", label: "Call details" });
    }
    if (hasPartner) {
        items.push({ key: "contact", label: "Contact" });
    }
    if (hasActivity) {
        items.push({ key: "activity_details", label: "Activity details" });
    }
    if (hasEmail) {
        items.push({ key: "send_email", label: "Send Email" });
    }
    return items;
}

/**
 * R62.2: adopt a parse answer onto the dialer selection. The selection object
 * is mutated in place; a parse answer for a number that is no longer the
 * current input is discarded (returns false).
 */
export function adoptParsedDial(selection, typed, parsed) {
    if (String(selection?.input ?? "") !== String(typed ?? "")) {
        return false;
    }
    if (parsed?.storeData) {
        selection.country = parsed.storeData;
    }
    if (parsed?.phone_number) {
        selection.input = parsed.phone_number;
    }
    return true;
}

export function formatVoipDuration(seconds) {
    const total = Math.max(Math.round(Number(seconds || 0)), 0);
    const hrs = Math.floor(total / 3600);
    const mins = Math.floor((total % 3600) / 60);
    const secs = total % 60;
    if (hrs > 0) {
        return `${hrs}h ${mins}m ${secs}s`;
    }
    if (mins > 0) {
        return `${mins}m ${secs}s`;
    }
    return `${secs}s`;
}

export function formatCallClock(seconds) {
    const total = Math.max(Math.floor(Number(seconds || 0)), 0);
    const hrs = Math.floor(total / 3600);
    const mins = Math.floor((total % 3600) / 60);
    const secs = total % 60;
    const pad = (n) => String(n).padStart(2, "0");
    if (hrs > 0) {
        return `${pad(hrs)}:${pad(mins)}:${pad(secs)}`;
    }
    return `${pad(mins)}:${pad(secs)}`;
}

export function toLuxonDateTime(value) {
    if (!value) {
        return null;
    }
    if (DateTime.isDateTime(value)) {
        return value.toLocal();
    }
    if (typeof value === "string") {
        const dt = deserializeDateTime(value);
        return dt && dt.isValid ? dt.toLocal() : null;
    }
    return null;
}

export function formatSimpleDatetime(value) {
    const dt = toLuxonDateTime(value);
    if (!dt) {
        return "";
    }
    const now = DateTime.local();
    const timeStr = dt.toFormat("h:mm a");
    if (dt.hasSame(now, "day")) {
        return `${_t("Today")}, ${timeStr}`;
    }
    if (dt.hasSame(now.minus({ days: 1 }), "day")) {
        return `${_t("Yesterday")}, ${timeStr}`;
    }
    return dt.toFormat("MM/dd/yy, h:mm a");
}

export function formatCompactTime(value) {
    const dt = toLuxonDateTime(value);
    return dt ? dt.toFormat("h:mm a") : "";
}

export function formatDateGroupLabel(value) {
    const dt = toLuxonDateTime(value);
    if (!dt) {
        return _t("Older");
    }
    const now = DateTime.local();
    if (dt.hasSame(now, "day")) {
        return _t("Today");
    }
    if (dt.hasSame(now.minus({ days: 1 }), "day")) {
        return _t("Yesterday");
    }
    return dt.toFormat("LLL d, yyyy");
}

export function formatActivityDueLabel(dateStr) {
    if (!dateStr) {
        return _t("Due: Today");
    }
    const dt = DateTime.fromISO(dateStr).startOf("day");
    const today = DateTime.local().startOf("day");
    if (dt.equals(today)) {
        return _t("Due: Today");
    }
    if (dt.equals(today.minus({ days: 1 }))) {
        return _t("Due: Yesterday");
    }
    return `${_t("Due:")} ${dt.toFormat("LLL d, yyyy")}`;
}

export function getCallStatusMeta(state, direction, { isLiveLocal = false } = {}) {
    const effectiveState =
        (state === "calling" || state === "ongoing") && !isLiveLocal
            ? "ended_unexpectedly"
            : state;
    const isIncoming = direction === "incoming";
    const arrowIcon = isIncoming ? "south_west" : "north_east";
    const map = {
        terminated: {
            label: _t("Completed"),
            badgeClass: "o_voip_badge_completed",
            textClass: "text-success",
        },
        missed: {
            label: _t("Missed"),
            badgeClass: "o_voip_badge_danger",
            textClass: "text-danger",
        },
        rejected: {
            label: _t("Rejected"),
            badgeClass: "o_voip_badge_danger",
            textClass: "text-danger",
        },
        aborted: {
            label: _t("Aborted"),
            badgeClass: "o_voip_badge_muted",
            textClass: "text-muted",
        },
        completed_elsewhere: {
            label: _t("Completed Elsewhere"),
            badgeClass: "o_voip_badge_muted",
            textClass: "text-muted",
        },
        calling: {
            label: _t("Ringing"),
            badgeClass: "o_voip_badge_warning",
            textClass: "text-warning",
        },
        ongoing: {
            label: _t("Ongoing"),
            badgeClass: "o_voip_badge_warning",
            textClass: "text-warning",
        },
        ended_unexpectedly: {
            label: _t("Ended Unexpectedly"),
            badgeClass: "o_voip_badge_warning",
            textClass: isIncoming ? "text-danger" : "text-muted",
        },
    };
    const info = map[effectiveState] || map.ended_unexpectedly;
    return {
        ...info,
        arrowIcon,
        effectiveState,
    };
}

/**
 * Split `text` into [{ text, match }] segments for plum highlighting of plain substring or T9 prefix.
 */
export function splitHighlightSegments(text, query) {
    const str = String(text || "");
    const q = String(query || "").trim();
    if (!str || !q) {
        return [{ text: str, match: false }];
    }
    const lowerStr = str.toLowerCase();
    const lowerQ = q.toLowerCase();
    const idx = lowerStr.indexOf(lowerQ);
    if (idx !== -1) {
        const res = [];
        if (idx > 0) {
            res.push({ text: str.slice(0, idx), match: false });
        }
        res.push({ text: str.slice(idx, idx + q.length), match: true });
        if (idx + q.length < str.length) {
            res.push({ text: str.slice(idx + q.length), match: false });
        }
        return res;
    }

    // Check T9 digit prefix against word starts
    if (/^[2-9]+$/.test(q)) {
        const t9 = [...str].map((ch) => {
            const norm = ch.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
            return T9_CHAR_MAP[norm] || (norm === " " ? " " : "x");
        });
        const t9Str = t9.join("");
        let pos = -1;
        if (t9Str.startsWith(q)) {
            pos = 0;
        } else {
            const spaceIdx = t9Str.indexOf(` ${q}`);
            if (spaceIdx !== -1) {
                pos = spaceIdx + 1;
            }
        }
        if (pos !== -1) {
            const res = [];
            if (pos > 0) {
                res.push({ text: str.slice(0, pos), match: false });
            }
            res.push({ text: str.slice(pos, pos + q.length), match: true });
            if (pos + q.length < str.length) {
                res.push({ text: str.slice(pos + q.length), match: false });
            }
            return res;
        }
    }

    return [{ text: str, match: false }];
}
