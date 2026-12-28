// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module **/

import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { _t } from "@web/core/l10n/translation";
import {
    buildSuggestions,
    buildTimelineBlocks,
    normaliseTarget,
    recordsHiddenByTimesheets,
    resolveActivities,
    suggestionCanTake,
    suggestionRecordKey,
} from "./assistant_model";
import { FrequencyViewerConfig } from "./frequency_viewer";
import {
    buildFakeProjectEvents,
    loadFakeEventRecords,
    shouldPopulateRandomFakeActivity,
} from "./fake_events";

function isoDate(d) {
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
}

function addDays(iso, delta) {
    const d = new Date(`${iso}T00:00:00`);
    d.setDate(d.getDate() + delta);
    return isoDate(d);
}

export class TimesheetAssistantAction extends Component {
    static template = "timesheet_grid.TimesheetAssistantAction";
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.state = proxy({
            loading: true,
            date: isoDate(new Date()),
            rules: [],
            blocks: [],
            suggestions: [],
            selectedKeys: [],
            selectionActive: false,
            timesheetsDay: [],
            projectMeta: {},
            matchScores: {},
            viewMode: "by_project",
            hasTracker: false,
            sampleLoaded: false,
        });
        // Matches learned since the last suggestions load; kept in browser storage.
        this.viewer = new FrequencyViewerConfig();
        // recordKey -> timesheet id of the day's row that took it.
        this.takenMap = {};

        onWillStart(async () => {
            await this.loadDay();
        });
    }

    projectName(projectId) {
        const meta = this.state.projectMeta[projectId];
        return (meta && meta.display_name) || "";
    }

    async loadDay() {
        this.state.loading = true;
        try {
            // R14.7: fetch the day's timesheets before computing the suggestions.
            const timesheets = await this.orm.searchRead(
                "account.analytic.line",
                [["date", "=", this.state.date], ["project_id", "!=", false]],
                ["id", "date", "project_id", "task_id", "name", "unit_amount"],
                { order: "id" }
            );
            this.state.timesheetsDay = timesheets || [];
            // R14.5: apply the pending learned matchings at the start of each load.
            this.viewer.applyPending();
            this.state.rules = await this.orm.call("account.analytic.line", "get_assistant_rules", []);
            const rawEvents = await this._loadEvents();
            // R14.2: browser activities on an Odoo page that no rule matched are resolved
            // by their address into their application (and record when the page is a
            // record page) on the server.
            const pageUrls = [
                ...new Set(
                    rawEvents
                        .filter(
                            (ev) =>
                                !ev.is_odoo_event &&
                                !ev.page &&
                                !ev.odooPage &&
                                ev.url &&
                                /\/(odoo|web|my)\//.test(ev.url)
                        )
                        .map((ev) => ev.url)
                ),
            ];
            let pages = {};
            if (pageUrls.length) {
                try {
                    pages =
                        (await this.orm.call(
                            "account.analytic.line",
                            "resolve_assistant_odoo_pages",
                            [pageUrls]
                        )) || {};
                } catch {
                    pages = {};
                }
            }
            const pageLookup = (url) => pages[url] || null;
            const activities = resolveActivities(rawEvents, this.state.rules, pageLookup);
            this.state.blocks = buildTimelineBlocks(activities, { minEventDuration: 60 });
            const projectIds = [];
            for (const block of this.state.blocks) {
                const target = normaliseTarget(block.target);
                if (target.project_id && !projectIds.includes(target.project_id)) {
                    projectIds.push(target.project_id);
                }
            }
            this.state.projectMeta = await this._loadProjectMeta(projectIds);
            await this._computeSuggestions();
        } finally {
            this.state.loading = false;
        }
    }

    async _loadEvents() {
        let events = [];
        try {
            events = (await this.orm.call(
                "account.analytic.line",
                "get_assistant_events",
                [this.state.date, this.state.date]
            )) || [];
        } catch {
            events = [];
        }
        this.state.hasTracker = events.length > 0;
        if (events.length) {
            return events;
        }
        // R18.1: without an activity tracker, load limited sample data (at most ten
        // timesheet-enabled non-template projects and one hundred non-template tasks).
        try {
            const records = await loadFakeEventRecords(this.orm);
            this.state.sampleLoaded = shouldPopulateRandomFakeActivity(records);
            return buildFakeProjectEvents(records);
        } catch {
            this.state.sampleLoaded = false;
            return [];
        }
    }

    async _loadProjectMeta(projectIds) {
        if (!projectIds.length) {
            return {};
        }
        let projects = [];
        try {
            projects = await this.orm.searchRead(
                "project.project",
                [["id", "in", projectIds]],
                ["allow_timesheets", "display_name"]
            );
        } catch {
            projects = [];
        }
        const meta = {};
        for (const project of projects || []) {
            meta[project.id] = project;
        }
        return meta;
    }

    /**
     * Hidden records of taken rows are excluded while their timesheet is in the day's
     * list. Learned matchings whose target record or timesheet no longer exists or is
     * not readable in the selected companies are skipped for scoring but stay stored
     * (R14.6).
     */
    async _computeSuggestions() {
        const dayIds = this.state.timesheetsDay.map((row) => row.id);
        const hidden = recordsHiddenByTimesheets(this.takenMap, dayIds);
        const validity = await this._resolveMatchingValidity(dayIds);
        const available = (entry, target) => {
            if (entry.timesheetId && !validity.timesheetIds.has(entry.timesheetId)) {
                return false;
            }
            if (target.task_id) {
                return validity.taskIds.has(target.task_id);
            }
            if (target.project_id) {
                return validity.projectIds.has(target.project_id);
            }
            return false;
        };
        const scores = this.viewer.computeScores(available);
        this.state.matchScores = Object.fromEntries(scores.entries());
        const all = buildSuggestions(
            this.state.blocks,
            this.state.projectMeta,
            this.viewer.activeMatchings(available)
        );
        for (const row of all) {
            row.hidden = hidden.has(suggestionRecordKey(row));
            row.score = scores.get(row.groupKey) || 0;
            row.canTake = suggestionCanTake(row, this.state.projectMeta);
        }
        this.state.suggestions = all.filter((row) => !row.hidden);
    }

    /** Resolve stored matchings' targets and timesheets with the current user's rights. */
    async _resolveMatchingValidity(dayIds) {
        const validity = {
            projectIds: new Set(),
            taskIds: new Set(),
            timesheetIds: new Set(dayIds || []),
        };
        const modelsData = {};
        for (const entry of this.viewer.matchings) {
            const target = normaliseTarget(entry.target);
            if (target.project_id) {
                const list = modelsData["project.project"] || [];
                if (!list.includes(target.project_id)) {
                    list.push(target.project_id);
                }
                modelsData["project.project"] = list;
            }
            if (target.task_id) {
                const list = modelsData["project.task"] || [];
                if (!list.includes(target.task_id)) {
                    list.push(target.task_id);
                }
                modelsData["project.task"] = list;
            }
        }
        const timesheetIds = this.viewer
            .timesheetIds()
            .filter((tid) => !validity.timesheetIds.has(tid));
        if (timesheetIds.length) {
            try {
                const rows = await this.orm.searchRead(
                    "account.analytic.line",
                    [["id", "in", timesheetIds]],
                    ["id"]
                );
                for (const row of rows || []) {
                    validity.timesheetIds.add(row.id);
                }
            } catch {
                // an unreadable timesheet is treated as missing
            }
        }
        if (Object.keys(modelsData).length) {
            try {
                const resolved = await this.orm.call(
                    "account.analytic.line",
                    "resolve_assistant_models_targets",
                    [modelsData]
                );
                for (const [modelName, entries] of Object.entries(resolved || {})) {
                    for (const entry of Object.values(entries || {})) {
                        if (modelName === "project.project") {
                            validity.projectIds.add(entry.source_id);
                        } else if (modelName === "project.task") {
                            validity.taskIds.add(entry.source_id);
                            if (Array.isArray(entry.project_id) && entry.project_id[0]) {
                                validity.projectIds.add(entry.project_id[0]);
                            }
                        }
                    }
                }
            } catch {
                // Access error on resolution: treat every matching target as unavailable.
            }
        }
        return validity;
    }

    onSelectRow(ev, row) {
        const key = suggestionRecordKey(row);
        if (this.state.selectedKeys.includes(key)) {
            this.state.selectedKeys = this.state.selectedKeys.filter((k) => k !== key);
        } else {
            this.state.selectedKeys = [...this.state.selectedKeys, key];
        }
        this.state.selectionActive = this.state.selectedKeys.length > 0;
    }

    onToggleSelection() {
        if (this.state.selectionActive) {
            this.state.selectedKeys = [];
            this.state.selectionActive = false;
        } else {
            this.state.selectionActive = true;
        }
    }

    isSelected(row) {
        return this.state.selectedKeys.includes(suggestionRecordKey(row));
    }

    canTake(row) {
        return suggestionCanTake(row, this.state.projectMeta);
    }

    async onTakeRow(row) {
        if (!row || !this.canTake(row)) {
            return;
        }
        const target = normaliseTarget(row.target);
        const vals = {
            name: row.name || "/",
            project_id: target.project_id || false,
            task_id: target.task_id || false,
            date: this.state.date,
            unit_amount: Math.round((Number(row.duration || 0) / 3600) * 100) / 100,
        };
        const ids = await this.orm.create("account.analytic.line", [vals]);
        const timesheetId = Array.isArray(ids) ? ids[0] : ids;
        // R14.7: the taken record hides while its timesheet is in the day's timesheet list.
        this.state.timesheetsDay = [
            ...this.state.timesheetsDay,
            {
                id: timesheetId,
                name: vals.name,
                date: this.state.date,
                project_id: target.project_id ? [target.project_id, this.projectName(target.project_id)] : false,
                task_id: false,
                unit_amount: vals.unit_amount,
            },
        ];
        // R14.4/R14.5: learn one matching per rule key of the activities the row gathers,
        // stored with the optional timesheet id; scores update only on the next load.
        this.viewer.learn(row.keys, target, timesheetId, row.name);
        this.takenMap[suggestionRecordKey(row)] = timesheetId;
        this.state.selectedKeys = this.state.selectedKeys.filter(
            (k) => k !== suggestionRecordKey(row)
        );
        this.state.selectionActive = this.state.selectedKeys.length > 0;
        await this._computeSuggestions();
    }

    async onUndoTake(row) {
        const recordKey = suggestionRecordKey(row);
        const timesheetId = this.takenMap[recordKey];
        this.viewer.forgetPending(row.keys, row.target, timesheetId);
        delete this.takenMap[recordKey];
        if (timesheetId) {
            this.state.timesheetsDay = this.state.timesheetsDay.filter(
                (entry) => entry.id !== timesheetId
            );
        }
        await this._computeSuggestions();
    }

    onDateShift(delta) {
        this.state.date = addDays(this.state.date, delta);
        this.loadDay();
    }

    onToday() {
        this.state.date = isoDate(new Date());
        this.loadDay();
    }

    openRules() {
        this.action.doAction("timesheet_grid.action_aw_rules_global");
    }

    openMyTimesheets() {
        this.action.doAction("hr_timesheet.act_hr_timesheet_line");
    }

    startTracker() {
        this.notification.add(
            _t("Install the activity tracker companion to capture activity automatically."),
            { type: "info" }
        );
    }
}

registry.category("actions").add("timesheet_grid.assistant", TimesheetAssistantAction);
