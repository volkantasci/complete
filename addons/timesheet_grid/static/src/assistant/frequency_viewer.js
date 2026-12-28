// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module **/

import { normaliseTarget, targetGroupKey, ruleKey, ruleTemplateKey } from "./assistant_model";

const STORAGE_KEY = "complete_ts_assistant_matchings";
const MAX_MATCH_AGE_MS = 30 * 24 * 60 * 60 * 1000;
const HALF_LIFE_MS = 14 * 24 * 60 * 60 * 1000;

export function readStoredMatchings(storage = window.localStorage) {
    try {
        const raw = storage.getItem(STORAGE_KEY);
        const parsed = raw ? JSON.parse(raw) : [];
        return Array.isArray(parsed) ? parsed : [];
    } catch {
        return [];
    }
}

export function writeStoredMatchings(matchings, storage = window.localStorage) {
    try {
        storage.setItem(STORAGE_KEY, JSON.stringify(matchings || []));
    } catch {
        // storage unavailable (private mode): keep the in-memory copy only
    }
}

/**
 * Frequency viewer local config (R14.4, R14.5, R14.6).
 *
 * The stored matchings list keeps its browser-storage key and shape; the learned
 * timesheet identifier is optional so older entries stay readable.
 */
export class FrequencyViewerConfig {
    constructor(storage = window.localStorage, now = () => Date.now()) {
        this.storage = storage;
        this.now = now;
        this.matchings = readStoredMatchings(storage);
        // Matchings learned since the last suggestions load do not affect scores until
        // the next load (R14.5).
        this.pending = [];
    }

    static get storageKey() {
        return STORAGE_KEY;
    }

    /** Apply pending learned matchings at the start of a suggestions load and clear them. */
    applyPending() {
        if (!this.pending.length) {
            return;
        }
        this.matchings = [...this.matchings, ...this.pending];
        this.pending = [];
        writeStoredMatchings(this.matchings, this.storage);
    }

    /** Learn the matchings of a taken row: one per distinct rule key, with the optional timesheet id. */
    learn(keys, target, timesheetId = null, suggestionTitle = null) {
        const cleanTarget = normaliseTarget(target);
        const normalisedKeys = [...new Set((keys || []).filter(Boolean))];
        for (const key of normalisedKeys) {
            const entry = {
                key,
                target: cleanTarget,
                groupKey: targetGroupKey(cleanTarget),
                suggestionTitle,
                date: this.now(),
            };
            if (timesheetId) {
                entry.timesheetId = timesheetId;
            }
            this.pending.push(entry);
        }
    }

    /** Undo a take before the next load: drop its pending matching, keep other scores. */
    forgetPending(keys, target, timesheetId = null) {
        const cleanTarget = normaliseTarget(target);
        const wantedKeys = new Set(keys || []);
        const groupKey = targetGroupKey(cleanTarget);
        this.pending = this.pending.filter((entry) => {
            if (wantedKeys.size && !wantedKeys.has(entry.key)) {
                return true;
            }
            if (entry.groupKey !== groupKey) {
                return true;
            }
            if (timesheetId && entry.timesheetId && entry.timesheetId !== timesheetId) {
                return true;
            }
            return false;
        });
    }

    /** Drop matchings older than the 30-day cutoff, including pending ones. */
    pruneExpired() {
        const cutoff = this.now() - MAX_MATCH_AGE_MS;
        this.matchings = this.matchings.filter((entry) => Number(entry.date || 0) >= cutoff);
        this.pending = this.pending.filter((entry) => Number(entry.date || 0) >= cutoff);
        writeStoredMatchings(this.matchings, this.storage);
    }

    /**
     * Remove the learnings of a deleted timesheet, reporting whether any had counted.
     * Deleting another timesheet does not apply the pending matchings (R14.6).
     */
    removeTimesheet(timesheetId) {
        if (!timesheetId) {
            return false;
        }
        const before = this.matchings.length;
        this.matchings = this.matchings.filter((entry) => entry.timesheetId !== timesheetId);
        const removed = this.matchings.length !== before;
        if (removed) {
            writeStoredMatchings(this.matchings, this.storage);
        }
        return removed;
    }

    /** Optional timesheet id carried by a matching (used to validate targets). */
    timesheetIds() {
        return [...new Set(this.matchings.map((entry) => entry.timesheetId).filter(Boolean))];
    }

    /**
     * Effective matchings used for scoring: pending ones are excluded, missing targets
     * are filtered by `isAvailable` (kept in storage so they score again when they
     * reappear), null suggestion titles are skipped, expired entries are dropped.
     */
    activeMatchings(isAvailable = () => true) {
        this.pruneExpired();
        return this.matchings.filter((entry) => {
            if (!entry.key && !entry.groupKey) {
                return false;
            }
            if (entry.suggestionTitle === null) {
                return false;
            }
            const cleanTarget = normaliseTarget(entry.target);
            if (!isAvailable(entry, cleanTarget)) {
                return false;
            }
            return true;
        });
    }

    /** Half-life weighted score per group key over the active matchings. */
    computeScores(isAvailable = () => true) {
        const scores = new Map();
        const now = this.now();
        for (const entry of this.activeMatchings(isAvailable)) {
            const age = Math.max(0, now - Number(entry.date || 0));
            const weight = Math.pow(0.5, age / HALF_LIFE_MS);
            const key = entry.groupKey || targetGroupKey(entry.target);
            scores.set(key, (scores.get(key) || 0) + weight);
            if (entry.key) {
                const keyScore = entry.key;
                scores.set(keyScore, (scores.get(keyScore) || 0) + weight);
            }
        }
        return scores;
    }

    /** The record to validate per match: task (or ticket) first, then project. */
    static recordToValidate(target) {
        const clean = normaliseTarget(target);
        if (clean.task_id) {
            return { model: "project.task", id: clean.task_id };
        }
        if (clean.project_id) {
            return { model: "project.project", id: clean.project_id };
        }
        return null;
    }

    /** Key a stored entry was saved under, with the legacy global-key fallback. */
    static entryKey(entry, suggestion) {
        if (entry && entry.key) {
            return entry.key;
        }
        if (entry && entry.groupKey) {
            return entry.groupKey;
        }
        return suggestion ? ruleKey(suggestion) : null;
    }
}

export const frequencyViewer = {
    storageKey: STORAGE_KEY,
    create(storage, now) {
        return new FrequencyViewerConfig(storage, now);
    },
    ruleTemplateKey,
    ruleKey,
};
