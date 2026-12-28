// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module **/

/**
 * Timesheets Assistant client model (batch 047 R14).
 *
 * Pure helpers kept free of OWL imports so they can be unit tested and reused by
 * the suggestion screen. Targets are {project_id, task_id} pairs; equivalent
 * targets (missing keys or false values) normalise to the same shape and group key.
 */

export const UNMATCHED_GROUP_KEY = "unmatched";

export function normaliseTarget(target) {
    const raw = target || {};
    const project = Array.isArray(raw.project_id) ? raw.project_id[0] : raw.project_id;
    const task = Array.isArray(raw.task_id) ? raw.task_id[0] : raw.task_id;
    return { project_id: project || false, task_id: task || false };
}

export function targetGroupKey(target) {
    const { project_id, task_id } = normaliseTarget(target);
    if (!project_id && !task_id) {
        return UNMATCHED_GROUP_KEY;
    }
    return `p${project_id || 0}:t${task_id || 0}`;
}

export function ruleTemplateKey(rule) {
    return rule && rule.template ? `template:${rule.template}` : null;
}

export function ruleMatchKey(rule) {
    return rule && rule.id !== undefined && rule.id !== null ? `match:${rule.id}` : null;
}

export function ruleKey(rule) {
    return ruleTemplateKey(rule) || ruleMatchKey(rule);
}

export function formatTemplate(template, event) {
    if (!template) {
        return "";
    }
    const values = {
        name: event.title || event.name || "",
        title: event.title || event.name || "",
        url: event.url || "",
        app: event.app || "",
    };
    return String(template).replace(/\{(\w+)\}/g, (match, key) =>
        key in values ? values[key] : match
    );
}

export function matchesRule(event, rule) {
    if (!rule || !rule.regex || rule.active === false) {
        return false;
    }
    const haystack = `${event.title || event.name || ""} ${event.url || ""}`;
    try {
        return new RegExp(rule.regex, "i").test(haystack);
    } catch {
        return false;
    }
}

export function findMatchingRule(event, rules) {
    for (const rule of rules || []) {
        if (matchesRule(event, rule)) {
            return rule;
        }
    }
    return null;
}

export function odooPageName(page, fallbackName) {
    const application = page && page.application;
    const recordName = page && page.record && page.record.display_name;
    if (application && recordName) {
        return `[${application}] ${recordName}`;
    }
    if (application) {
        return application;
    }
    return fallbackName || "";
}

export function eventDurationSeconds(event) {
    if (typeof event.duration === "number" && !Number.isNaN(event.duration)) {
        return Math.max(0, event.duration);
    }
    const start = event.start ? new Date(event.start).getTime() : NaN;
    const stop = event.stop ? new Date(event.stop).getTime() : NaN;
    if (!Number.isNaN(start) && !Number.isNaN(stop)) {
        return Math.max(0, Math.round((stop - start) / 1000));
    }
    return 0;
}

function isAwayEvent(event) {
    return Boolean(event.isAway || event.kind === "away" || event.inactive);
}

function cloneTarget(target) {
    return normaliseTarget(target);
}

/**
 * Resolve chronologically ordered raw events against the assistant rules.
 *
 * Returns activities carrying the displayed name, the rule key(s), the normalised
 * target and the grouping key. Key events (matched rules and Odoo pages) name the
 * activities after them; server Odoo events set only the active target and clear
 * the active name/template/matches/description/key/always-active flag (R14.2).
 */
export function resolveActivities(rawEvents, rules, pageLookup = null) {
    const ordered = [...(rawEvents || [])].sort((a, b) => {
        const ta = new Date(a.start || 0).getTime();
        const tb = new Date(b.start || 0).getTime();
        return ta - tb;
    });
    let active = null;
    const activities = [];
    for (const raw of ordered) {
        const title = raw.title || raw.name || "";
        const duration = eventDurationSeconds(raw);
        const ownTarget = cloneTarget({
            project_id: raw.project_id,
            task_id: raw.task_id,
        });
        if (raw.is_odoo_event || raw.isOdooEvent) {
            // Server Odoo event: names only itself, sets the active target and clears
            // the active naming state so following activities fall back to their own title.
            const target = ownTarget;
            const activity = {
                ...raw,
                title,
                name: title,
                duration,
                isOdooEvent: true,
                target,
                groupKey: targetGroupKey(target),
                template: null,
                matches: null,
                description: null,
                key: null,
                alwaysActive: false,
                nameSource: "self",
            };
            activities.push(activity);
            active = {
                target,
                name: null,
                template: null,
                matches: null,
                description: null,
                key: null,
                alwaysActive: false,
                nameSource: null,
            };
            continue;
        }
        if (isAwayEvent(raw)) {
            activities.push({
                ...raw,
                title,
                name: title,
                duration,
                isAway: true,
                target: ownTarget,
                groupKey: targetGroupKey(ownTarget),
                template: null,
                matches: null,
                description: null,
                key: null,
                alwaysActive: false,
                nameSource: "self",
            });
            // An away/inactive interval closes the current carry (R14.3).
            active = active ? { ...active, carryClosed: true, nameSource: null } : null;
            if (active && active.key) {
                active = {
                    ...active,
                    name: null,
                    template: null,
                    matches: null,
                    description: null,
                    key: null,
                    alwaysActive: false,
                };
            }
            continue;
        }
        const rule = findMatchingRule(raw, rules);
        if (rule) {
            const target = cloneTarget({
                project_id: rule.project_id || raw.project_id,
                task_id: rule.task_id || raw.task_id,
            });
            const name = formatTemplate(rule.template, raw) || title;
            const template = rule.template || null;
            const matches = [rule.id];
            const description = rule.description || null;
            const key = ruleKey(rule);
            const alwaysActive = Boolean(rule.always_active);
            const activity = {
                ...raw,
                title,
                name,
                duration,
                target,
                groupKey: targetGroupKey(target),
                template,
                matches,
                description,
                key,
                alwaysActive,
                sideActivity: Boolean(rule.side_activity),
                ruleId: rule.id,
                nameSource: "rule",
            };
            activities.push(activity);
            active = {
                target,
                name,
                template,
                matches,
                description,
                key,
                alwaysActive,
                nameSource: "rule",
                carryClosed: false,
            };
            continue;
        }
        let page = raw.page || raw.odooPage;
        if (!page && pageLookup && raw.url) {
            page = pageLookup(raw.url) || null;
        }
        if (page && (page.application || (page.record && page.record.display_name))) {
            // Odoo page activity: named after its application/record with a plain
            // placeholder template; it is a key activity for what follows.
            const name = odooPageName(page, title);
            const target = cloneTarget({
                project_id: page.project_id || raw.project_id,
                task_id: page.task_id || raw.task_id,
            });
            const template = name;
            const activity = {
                ...raw,
                title,
                name,
                duration,
                target,
                groupKey: targetGroupKey(target),
                template,
                matches: [],
                description: null,
                key: ruleKey({ template }),
                alwaysActive: false,
                nameSource: "odoo_page",
            };
            activities.push(activity);
            active = {
                target,
                name,
                template,
                matches: [],
                description: null,
                key: activity.key,
                alwaysActive: false,
                nameSource: "odoo_page",
                carryClosed: false,
            };
            continue;
        }
        // Ordinary activity: inherit the active key-event naming when one is set;
        // otherwise fall back to the own title and the active/own target.
        if (active && (active.key || active.name)) {
            const target = cloneTarget(active.target);
            const activity = {
                ...raw,
                title,
                name: active.name || title,
                duration,
                target,
                groupKey: targetGroupKey(target),
                template: active.template,
                matches: active.matches,
                description: active.description,
                key: active.key,
                alwaysActive: Boolean(active.alwaysActive),
                nameSource: active.nameSource,
            };
            activities.push(activity);
            continue;
        }
        if (active && (active.target.project_id || active.target.task_id)) {
            const target = cloneTarget(active.target);
            activities.push({
                ...raw,
                title,
                name: title,
                duration,
                target,
                groupKey: targetGroupKey(target),
                template: null,
                matches: null,
                description: null,
                key: null,
                alwaysActive: false,
                nameSource: "self",
            });
            continue;
        }
        const target = ownTarget;
        activities.push({
            ...raw,
            title,
            name: title,
            duration,
            target,
            groupKey: targetGroupKey(target),
            template: null,
            matches: null,
            description: null,
            key: null,
            alwaysActive: false,
            nameSource: "self",
        });
    }
    return activities;
}

function makeBlock(activities, nameSource) {
    const total = activities.reduce((acc, act) => acc + Number(act.duration || 0), 0);
    const source = nameSource || activities[activities.length - 1];
    const target = cloneTarget(source.target);
    const keys = [];
    for (const act of activities) {
        if (act.key && !keys.includes(act.key)) {
            keys.push(act.key);
        }
    }
    return {
        start: activities[0] && (activities[0].start || null),
        stop: activities[activities.length - 1] && (activities[activities.length - 1].stop || null),
        duration: total,
        activities,
        name: source.name || "",
        description: source.description || null,
        template: source.template || null,
        matches: source.matches || null,
        target,
        groupKey: targetGroupKey(target),
        keys,
        isOdooEvent: Boolean(source.isOdooEvent),
        isAway: Boolean(source.isAway),
        isShort: total < (source.minEventDuration || 0),
    };
}

/**
 * Build the timeline blocks with the R14.2/R14.3 packing rules:
 * - Odoo events are never packed with a neighbour; a short event before them is
 *   never aggregated into them;
 * - short events after an Odoo event are packed into the next real activity;
 * - a short group following another short group is added to the previous short
 *   group (fast switching);
 * - an away/inactive interval closes the carry so the next short group starts fresh.
 */
export function buildTimelineBlocks(activities, options = {}) {
    const minDuration = options.minEventDuration ?? 60;
    const blocks = [];
    // Consecutive short events form one pending short group whose total duration can
    // pass the minimum event duration; a following real activity packs that group
    // into itself, while an away interval or an Odoo event closes the carry so the
    // next short group starts fresh (R14.3).
    let pendingShort = [];
    const pendingTotal = () =>
        pendingShort.reduce((acc, act) => acc + Number(act.duration || 0), 0);
    const flushPendingAsBlocks = () => {
        if (!pendingShort.length) {
            return;
        }
        blocks.push(makeBlock(pendingShort, pendingShort[pendingShort.length - 1]));
        pendingShort = [];
    };
    for (const activity of activities || []) {
        const duration = Number(activity.duration || 0);
        if (activity.isAway || activity.isOdooEvent) {
            flushPendingAsBlocks();
            blocks.push(makeBlock([activity], activity));
            continue;
        }
        if (duration < minDuration) {
            pendingShort.push(activity);
            // A short group that reaches the minimum is final on its own; the next
            // short group starts fresh instead of absorbing it.
            if (pendingTotal() >= minDuration) {
                flushPendingAsBlocks();
            }
            continue;
        }
        // Real activity: attach the pending short events to it; keep its own naming.
        const gathered = [...pendingShort, activity];
        pendingShort = [];
        const block = makeBlock(gathered, activity);
        block.isShort = block.duration < minDuration;
        blocks.push(block);
    }
    flushPendingAsBlocks();
    return blocks;
}

export function suggestionCanTake(suggestion, projectMeta = {}) {
    if (!suggestion) {
        return false;
    }
    const { project_id, task_id } = normaliseTarget(suggestion.target);
    if (!project_id && !task_id) {
        return false;
    }
    if (suggestion.groupKey === UNMATCHED_GROUP_KEY) {
        return false;
    }
    if (!project_id) {
        return false;
    }
    const meta = projectMeta[project_id];
    if (meta && meta.allow_timesheets === false) {
        return false;
    }
    return true;
}

/**
 * Build the by-project (suggestions) rows from the timeline blocks: rows are grouped
 * by the normalised target group key; all unmatched blocks share the unmatched group.
 */
export function buildSuggestions(blocks, projectMeta = {}, matchings = []) {
    const groups = new Map();
    for (const block of blocks || []) {
        if (block.isAway) {
            continue;
        }
        const key = block.groupKey;
        if (!groups.has(key)) {
            groups.set(key, {
                groupKey: key,
                target: cloneTarget(block.target),
                duration: 0,
                activities: [],
                blocks: [],
                keys: [],
                name: block.name,
                description: block.description,
                template: block.template,
                matches: block.matches,
            });
        }
        const row = groups.get(key);
        row.duration += Number(block.duration || 0);
        row.blocks.push(block);
        for (const act of block.activities) {
            row.activities.push(act);
            if (act.key && !row.keys.includes(act.key)) {
                row.keys.push(act.key);
            }
        }
    }
    // R14.4: matchings learned under a rule key move the row to the learned target.
    const byKey = new Map();
    for (const entry of matchings || []) {
        if (entry && entry.key && entry.target && (entry.target.project_id || entry.target.task_id)) {
            const target = cloneTarget(entry.target);
            const gk = targetGroupKey(target);
            byKey.set(entry.key, { target, groupKey: gk });
        }
    }
    const rows = [...groups.values()];
    for (const row of rows) {
        const learned = row.keys.map((k) => byKey.get(k)).filter(Boolean);
        if (row.groupKey === UNMATCHED_GROUP_KEY && learned.length) {
            const target = cloneTarget(learned[0].target);
            row.target = target;
            row.groupKey = targetGroupKey(target);
        }
        row.canTake = suggestionCanTake(row, projectMeta);
        row.title = row.name;
    }
    // Re-group rows that moved to a learned target.
    const regrouped = new Map();
    for (const row of rows) {
        if (!regrouped.has(row.groupKey)) {
            regrouped.set(row.groupKey, row);
            continue;
        }
        const existing = regrouped.get(row.groupKey);
        existing.duration += row.duration;
        existing.blocks.push(...row.blocks);
        existing.activities.push(...row.activities);
        for (const k of row.keys) {
            if (!existing.keys.includes(k)) {
                existing.keys.push(k);
            }
        }
    }
    return [...regrouped.values()];
}

/**
 * A record taken by a timesheet stays hidden only while that timesheet is in the
 * day's timesheet list; the hidden map is kept so the record hides again when the
 * timesheet comes back (R14.7).
 */
export function isRecordHidden(takenMap, recordKey, dayTimesheetIds) {
    const timesheetId = takenMap && takenMap[recordKey];
    if (!timesheetId) {
        return false;
    }
    return (dayTimesheetIds || []).includes(timesheetId);
}

export function recordsHiddenByTimesheets(takenMap, dayTimesheetIds) {
    const hidden = new Set();
    for (const [recordKey, timesheetId] of Object.entries(takenMap || {})) {
        if ((dayTimesheetIds || []).includes(timesheetId)) {
            hidden.add(recordKey);
        }
    }
    return hidden;
}

export function suggestionRecordKey(suggestion) {
    return `${suggestion.groupKey}|${suggestion.name || ""}`;
}
