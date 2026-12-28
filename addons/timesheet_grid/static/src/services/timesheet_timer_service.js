// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { proxy } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { session } from "@web/session";
import { formatGridFloatFactor, formatGridFloatTime, parseGridFloatFactor, parseGridFloatTime } from "@web_grid/grid_components";

function todayIso() {
    const d = new Date();
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
}

export function formatHhMmSs(totalSeconds) {
    const secs = Math.max(0, Math.floor(Number(totalSeconds || 0)));
    const h = Math.floor(secs / 3600);
    const m = Math.floor((secs % 3600) / 60);
    const s = secs % 60;
    const mm = String(m).padStart(2, "0");
    const ss = String(s).padStart(2, "0");
    return `${h}h ${mm}m ${ss}s`;
}

export function formatCompactHhMm(hoursFloat) {
    const totalMin = Math.round(Math.abs(Number(hoursFloat || 0)) * 60);
    const h = Math.floor(totalMin / 60);
    const m = totalMin % 60;
    const sign = Number(hoursFloat || 0) < 0 ? "-" : "";
    return `${sign}${h}h ${String(m).padStart(2, "0")}m`;
}

export function formatSessionHhMm(totalSeconds) {
    const totalMin = Math.floor(Math.max(0, Number(totalSeconds || 0)) / 60);
    const h = String(Math.floor(totalMin / 60)).padStart(2, "0");
    const m = String(totalMin % 60).padStart(2, "0");
    return `${h}h${m}`;
}

export function roundTimerMinutes(rawMinutes, minimum, rounding) {
    let mins = Math.max(Number(rawMinutes || 0), Number(minimum || 0));
    const step = Number(rounding || 0);
    if (step > 0) {
        mins = Math.ceil(mins / step) * step;
    }
    return mins;
}

export function parseDurationToSeconds(rawText) {
    const text = String(rawText ?? "").trim();
    if (!text) {
        return 0;
    }
    const hms = text.match(/^(?:(\d+)\s*h)?\s*(?:(\d+)\s*m)?\s*(?:(\d+)\s*s)?$/i);
    if (hms && (hms[1] !== undefined || hms[2] !== undefined || hms[3] !== undefined)) {
        const h = parseInt(hms[1] || "0", 10);
        const m = parseInt(hms[2] || "0", 10);
        const s = parseInt(hms[3] || "0", 10);
        return h * 3600 + m * 60 + s;
    }
    const hours = parseGridFloatTime(text);
    return Math.max(0, Math.round(hours * 3600));
}

/** R10.4: append the database name and the user identifier to a timer storage key. */
export function scopedStorageKey(baseKey, dbName, userId) {
    const db = dbName || "default";
    const uid = Number(userId) || 0;
    return `${baseKey}.db_${db}.user_${uid}`;
}

/**
 * R10.4 storage keys of the timer for one database, user and day.
 * The active timer sessions key keeps its baseline name and payload shape; the
 * first-open time, manual change, running session state and active timesheet
 * identifier are scoped by database and user so two databases or two users in
 * the same browser never share a running timer or a manual override.
 */
export function timerStorageKeys(scope = {}) {
    const dbName = scope.dbName ?? (session && session.db) ?? "";
    const userId = Number(scope.userId ?? user.userId ?? 0);
    const date = scope.date || todayIso();
    const base = `${userId}_${date}`;
    return {
        sessions: `complete_ts_session_${base}`,
        runState: scopedStorageKey(`complete_ts_timer_run_${base}`, dbName, userId),
        firstOpen: scopedStorageKey(`complete_ts_first_open_${base}`, dbName, userId),
        manualChange: scopedStorageKey(`complete_ts_manual_change_${base}`, dbName, userId),
        activeTimesheet: scopedStorageKey(`complete_ts_active_timesheet_${base}`, dbName, userId),
    };
}

export const LAST_VISITED_STORAGE_KEY = "complete_ts_last_visited_task";

export function writeLastVisitedRecord(taskId) {
    try {
        if (taskId) {
            window.localStorage.setItem(LAST_VISITED_STORAGE_KEY, String(taskId));
        } else {
            window.localStorage.removeItem(LAST_VISITED_STORAGE_KEY);
        }
    } catch {
        // Ignore storage errors
    }
}

export const completeStaticTimerService = {
    dependencies: ["lazy_session"],
    start(env, { lazy_session }) {
        const state = proxy({
            ready: false,
            visible: false,
            displayAssistant: false,
            sessionActive: false,
            sessionStartedAt: null, // epoch ms
            timerStartedAt: null, // epoch ms when current entry timer began
            accumulatedSeconds: 0,
            manualEdited: false,
            pausedForInput: false,
            nowMs: Date.now(),
            sessionsToday: [], // [{ startLabel, endLabel, seconds }]
            firstOpenAt: null, // epoch ms: first timer open of the day
            activeTimesheetId: false, // active timesheet identifier of the running timer
            employeeData: null,
            roundingValues: { minimum_duration: 15, rounding: 15 },
            defaultValues: {},
        });

        // R10.4: database + user scoped keys (see timerStorageKeys).
        const keys = timerStorageKeys();

        const readJson = (key) => {
            try {
                const raw = window.localStorage.getItem(key);
                return raw ? JSON.parse(raw) : null;
            } catch {
                return null;
            }
        };
        const writeJson = (key, value) => {
            try {
                window.localStorage.setItem(key, JSON.stringify(value));
            } catch {
                // Ignore storage errors
            }
        };

        const loadPersistedSession = () => {
            // Baseline sessions key: completed session intervals and baseline payload.
            const sessions = readJson(keys.sessions);
            if (sessions && Array.isArray(sessions.sessionsToday)) {
                state.sessionsToday = sessions.sessionsToday;
            }
            // Running state, manual override, first-open time and active
            // timesheet identifier are only read from the database/user scoped
            // keys, never from the shared baseline sessions key, so two
            // databases or two users in one browser cannot leak a running timer
            // or a manual override into each other.
            const run = readJson(keys.runState);
            if (run) {
                state.sessionActive = Boolean(run.sessionActive);
                state.sessionStartedAt = run.sessionStartedAt || null;
                state.timerStartedAt = run.timerStartedAt || null;
                state.accumulatedSeconds = Number(run.accumulatedSeconds || 0);
            }
            const manual = readJson(keys.manualChange);
            if (manual) {
                state.manualEdited = Boolean(manual.manualEdited);
            }
            const firstOpen = readJson(keys.firstOpen);
            if (firstOpen && firstOpen.firstOpenAt) {
                state.firstOpenAt = firstOpen.firstOpenAt;
            }
            const active = readJson(keys.activeTimesheet);
            if (active && active.timesheetId) {
                state.activeTimesheetId = active.timesheetId;
            }
        };

        const persistSession = () => {
            const now = Date.now();
            if (!state.firstOpenAt) {
                state.firstOpenAt = now;
            }
            // Baseline sessions key and payload shape stay unchanged.
            writeJson(keys.sessions, {
                sessionActive: state.sessionActive,
                sessionStartedAt: state.sessionStartedAt,
                timerStartedAt: state.timerStartedAt,
                accumulatedSeconds: state.accumulatedSeconds,
                manualEdited: state.manualEdited,
                sessionsToday: state.sessionsToday,
            });
            // Database/user scoped copies of the running state, manual override,
            // first-open time and active timesheet identifier.
            writeJson(keys.runState, {
                sessionActive: state.sessionActive,
                sessionStartedAt: state.sessionStartedAt,
                timerStartedAt: state.timerStartedAt,
                accumulatedSeconds: state.accumulatedSeconds,
            });
            writeJson(keys.manualChange, { manualEdited: state.manualEdited });
            writeJson(keys.firstOpen, { firstOpenAt: state.firstOpenAt });
            if (state.activeTimesheetId) {
                writeJson(keys.activeTimesheet, { timesheetId: state.activeTimesheetId });
            } else {
                try {
                    window.localStorage.removeItem(keys.activeTimesheet);
                } catch {
                    // Ignore storage errors
                }
            }
        };

        const setActiveTimesheet = (timesheetId) => {
            state.activeTimesheetId = timesheetId || false;
            try {
                if (state.activeTimesheetId) {
                    writeJson(keys.activeTimesheet, { timesheetId: state.activeTimesheetId });
                } else {
                    window.localStorage.removeItem(keys.activeTimesheet);
                }
            } catch {
                // Ignore storage errors
            }
        };

        loadPersistedSession();

        lazy_session.getValue("display_timesheets_systray", (val) => {
            state.visible = Boolean(val);
            state.ready = true;
        });
        lazy_session.getValue("display_timesheets_assistant", (val) => {
            state.displayAssistant = Boolean(val);
        });

        lazy_session.getValue("timesheet_systray_employee_data", (val) => {
            if (val) {
                state.employeeData = val;
            }
        });
        lazy_session.getValue("timesheet_rounding_values", (val) => {
            if (val) {
                state.roundingValues = val;
            }
        });
        lazy_session.getValue("timesheet_default_values", (val) => {
            if (val) {
                state.defaultValues = val;
            }
        });

        const formatClock = (epochMs) => {
            const dt = new Date(epochMs);
            return `${String(dt.getHours()).padStart(2, "0")}:${String(dt.getMinutes()).padStart(2, "0")}`;
        };

        const getElapsedSeconds = () => {
            let secs = state.accumulatedSeconds;
            if (state.sessionActive && !state.pausedForInput && state.timerStartedAt) {
                secs += Math.max(0, Math.floor((state.nowMs - state.timerStartedAt) / 1000));
            }
            return secs;
        };

        const startSession = () => {
            const now = Date.now();
            if (!state.firstOpenAt) {
                state.firstOpenAt = now;
            }
            state.sessionActive = true;
            state.sessionStartedAt = now;
            state.timerStartedAt = now;
            state.nowMs = now;
            persistSession();
        };

        const endSession = () => {
            const now = Date.now();
            if (state.sessionActive && state.sessionStartedAt) {
                const durSec = Math.max(0, Math.floor((now - state.sessionStartedAt) / 1000));
                state.sessionsToday = [
                    ...state.sessionsToday,
                    {
                        startLabel: formatClock(state.sessionStartedAt),
                        endLabel: formatClock(now),
                        seconds: durSec,
                    },
                ];
            }
            state.accumulatedSeconds = getElapsedSeconds();
            state.sessionActive = false;
            state.sessionStartedAt = null;
            state.timerStartedAt = null;
            state.activeTimesheetId = false;
            persistSession();
        };

        const resetTimer = () => {
            const now = Date.now();
            state.accumulatedSeconds = 0;
            state.manualEdited = false;
            state.pausedForInput = false;
            state.timerStartedAt = state.sessionActive ? now : null;
            state.nowMs = now;
            state.activeTimesheetId = false;
            persistSession();
        };

        const pauseForManualInput = () => {
            state.accumulatedSeconds = getElapsedSeconds();
            state.timerStartedAt = null;
            state.pausedForInput = true;
        };

        const resumeFromManualInput = (newSeconds, wasEdited) => {
            const now = Date.now();
            state.accumulatedSeconds = Math.max(0, Math.floor(newSeconds));
            if (wasEdited) {
                state.manualEdited = true;
            }
            state.pausedForInput = false;
            state.timerStartedAt = state.sessionActive ? now : null;
            state.nowMs = now;
            persistSession();
        };

        const tick = () => {
            if (state.sessionActive && !state.pausedForInput) {
                state.nowMs = Date.now();
            }
        };

        return {
            state,
            storageKeys: keys,
            getElapsedSeconds,
            startSession,
            endSession,
            resetTimer,
            pauseForManualInput,
            resumeFromManualInput,
            setActiveTimesheet,
            tick,
            computeSaveHours() {
                const secs = getElapsedSeconds();
                const rawMinutes = secs / 60.0;
                if (state.manualEdited) {
                    return Math.round((secs / 3600.0) * 10000) / 10000;
                }
                const cfg = state.roundingValues || { minimum_duration: 15, rounding: 15 };
                const roundedMin = roundTimerMinutes(rawMinutes, cfg.minimum_duration, cfg.rounding);
                return Math.round((roundedMin / 60.0) * 10000) / 10000;
            },
            getTotalSessionSecondsToday() {
                return state.sessionsToday.reduce((acc, item) => acc + (item.seconds || 0), 0);
            },
        };
    },
};

export const completeSystrayCacheService = {
    dependencies: ["lazy_session"],
    start(env, { lazy_session }) {
        const state = proxy({
            timesheetsToday: [],
            employeeData: null,
            roundingValues: { minimum_duration: 15, rounding: 15 },
            displayAssistant: false,
        });

        lazy_session.getValue("timesheets_today", (val) => {
            if (Array.isArray(val)) {
                state.timesheetsToday = val;
            }
        });
        lazy_session.getValue("timesheet_systray_employee_data", (val) => {
            if (val) {
                state.employeeData = val;
            }
        });
        lazy_session.getValue("timesheet_rounding_values", (val) => {
            if (val) {
                state.roundingValues = val;
            }
        });
        lazy_session.getValue("display_timesheets_assistant", (val) => {
            state.displayAssistant = Boolean(val);
        });

        // R11: the prefill value is read once on open and kept in memory so the stale
        // prefill can be discarded only when storage still holds the value read.
        let prefilledTaskId = null;
        const readPrefill = () => {
            try {
                const raw = window.localStorage.getItem(LAST_VISITED_STORAGE_KEY);
                prefilledTaskId = raw ? Number(raw) : null;
            } catch {
                prefilledTaskId = null;
            }
            return prefilledTaskId;
        };
        const discardStalePrefill = () => {
            try {
                const raw = window.localStorage.getItem(LAST_VISITED_STORAGE_KEY);
                const current = raw ? Number(raw) : null;
                if (current !== null && current === prefilledTaskId) {
                    window.localStorage.removeItem(LAST_VISITED_STORAGE_KEY);
                }
            } catch {
                // Ignore storage errors
            }
            prefilledTaskId = null;
        };

        const refresh = async () => {
            const res = await rpc("/timesheet_grid/timesheet_systray_user_data", {});
            if (res) {
                state.employeeData = res.employee_data || state.employeeData;
                state.timesheetsToday = res.timesheets_today || [];
                state.roundingValues = res.rounding_values || state.roundingValues;
                state.displayAssistant = Boolean(res.display_assistant);
            }
            return state;
        };

        return { state, refresh, readPrefill, discardStalePrefill };
    },
};

export const completeGridUomService = {
    dependencies: ["timesheet_uom"],
    start(_env, services) {
        const uomSvc = services.timesheet_uom;
        const isDaysMode = () => uomSvc.timesheetWidget !== "float_time";
        const factor = () => Number(user.activeCompany.timesheet_uom_factor || 1);

        const format = (val, opts = {}) => {
            if (isDaysMode()) {
                const f = factor();
                const formatted = formatGridFloatFactor(val, { factor: f });
                if (opts.signed && Number(val || 0) > 0) {
                    return `+${formatted}`;
                }
                return formatted;
            }
            return formatGridFloatTime(val, opts);
        };

        const parse = (rawText) => {
            if (isDaysMode()) {
                return parseGridFloatFactor(rawText, { factor: factor() });
            }
            return parseGridFloatTime(rawText);
        };

        return { isDaysMode, factor, format, parse };
    },
};

const serviceReg = registry.category("services");
serviceReg.add("static_timesheet_timer", completeStaticTimerService);
serviceReg.add("timesheet_systray_cache", completeSystrayCacheService);
serviceReg.add("timesheet_grid_uom", completeGridUomService);
