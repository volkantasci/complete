// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { beforeEach, describe, expect, test } from "@odoo/hoot";
import {
    buildSuggestions,
    buildTimelineBlocks,
    odooPageName,
    recordsHiddenByTimesheets,
    resolveActivities,
    suggestionCanTake,
    targetGroupKey,
} from "../src/assistant/assistant_model";
import { FrequencyViewerConfig } from "../src/assistant/frequency_viewer";
import {
    MAX_FAKE_PROJECTS,
    MAX_FAKE_TASKS,
    buildFakeProjectEvents,
    loadFakeEventRecords,
    shouldPopulateRandomFakeActivity,
} from "../src/assistant/fake_events";

class MemoryStorage {
    constructor() {
        this.store = new Map();
    }
    getItem(key) {
        return this.store.has(key) ? this.store.get(key) : null;
    }
    setItem(key, value) {
        this.store.set(key, String(value));
    }
}

let storage;
beforeEach(() => {
    storage = new MemoryStorage();
});

describe.current.tags("headless");

const RULES = [
    {
        id: 1,
        name: "Editor",
        regex: "code",
        template: "Coding in {name}",
        description: "Development",
        project_id: [10, "Proj"],
        task_id: [20, "Task"],
        active: true,
    },
];

test("R14.1: equivalent targets share the normalised group key, unmatched keeps both false", () => {
    expect(targetGroupKey({})).toBe(targetGroupKey({ project_id: false, task_id: false }));
    expect(targetGroupKey({ project_id: [1, "P"] })).toBe(targetGroupKey({ project_id: 1 }));
    expect(targetGroupKey({})).toBe("unmatched");
    expect(targetGroupKey({ project_id: 1, task_id: 2 })).toBe("p1:t2");
});

test("R14.1/R14.2: key events name following activities and Odoo events only name themselves", () => {
    const activities = resolveActivities(
        [
            { id: 1, title: "VSCode", start: "2026-01-01 09:00:00", duration: 1800, url: "code" },
            { id: 2, title: "VSCode", start: "2026-01-01 09:30:00", duration: 300, url: "code" },
            {
                id: 3,
                title: "Meeting",
                start: "2026-01-01 10:00:00",
                duration: 1800,
                is_odoo_event: true,
                project_id: [12, "Meet"],
            },
            { id: 4, title: "Slack", start: "2026-01-01 10:30:00", duration: 60, url: "slack" },
            { id: 5, title: "Browser", start: "2026-01-01 10:31:00", duration: 900, url: "docs" },
        ],
        RULES
    );
    expect(activities[0].name).toBe("Coding in VSCode");
    expect(activities[0].key).toBe("template:Coding in {name}");
    expect(activities[1].name).toBe("Coding in VSCode");
    expect(activities[1].key).toBe(activities[0].key);
    expect(activities[2].name).toBe("Meeting");
    expect(activities[2].isOdooEvent).toBe(true);
    expect(activities[2].template).toBe(null);
    expect(activities[2].key).toBe(null);
    expect(activities[2].target.project_id).toBe(12);
    expect(activities[3].name).toBe("Slack");
    expect(activities[3].key).toBe(null);
    expect(activities[3].description).toBe(null);
    expect(activities[3].target.project_id).toBe(12);
    expect(activities[4].name).toBe("Browser");
});

test("R14.2: Odoo page rows read the application name and bracketed record name", () => {
    expect(odooPageName({ application: "Timesheets" }, "x")).toBe("Timesheets");
    expect(
        odooPageName({ application: "Timesheets", record: { display_name: "Task A" } }, "x")
    ).toBe("[Timesheets] Task A");
    const activities = resolveActivities(
        [
            {
                id: 1,
                title: "browser",
                start: "2026-01-01 09:00:00",
                duration: 1200,
                page: { application: "Projects", record: { display_name: "Project A" } },
            },
            { id: 2, title: "VSCode", start: "2026-01-01 09:20:00", duration: 600, url: "code" },
        ],
        []
    );
    expect(activities[0].name).toBe("[Projects] Project A");
    expect(activities[0].template).toBe("[Projects] Project A");
    expect(activities[0].key).toBe("template:[Projects] Project A");
    expect(activities[1].name).toBe("[Projects] Project A");
});

test("R14.2/R14.3: Odoo events are never packed and away resets the short carry", () => {
    const activities = resolveActivities(
        [
            { id: 1, title: "Quick", start: "2026-01-01 09:00:00", duration: 30 },
            { id: 2, title: "Meeting", start: "2026-01-01 09:00:30", duration: 1800, is_odoo_event: true },
            { id: 3, title: "Mail", start: "2026-01-01 09:30:30", duration: 100, url: "mail" },
            { id: 4, title: "Mail", start: "2026-01-01 09:32:10", duration: 600, url: "mail" },
        ],
        []
    );
    const blocks = buildTimelineBlocks(activities, { minEventDuration: 120 });
    expect(blocks.length).toBe(3);
    expect(blocks[0].name).toBe("Quick");
    expect(blocks[0].duration).toBe(30);
    expect(blocks[1].isOdooEvent).toBe(true);
    expect(blocks[2].name).toBe("Mail");
    expect(blocks[2].duration).toBe(700);
    expect(blocks[2].activities.length).toBe(2);

    const withAway = resolveActivities(
        [
            { id: 1, title: "A", start: "2026-01-01 09:00:00", duration: 40 },
            { id: 2, title: "Away", start: "2026-01-01 09:01:00", duration: 600, isAway: true },
            { id: 3, title: "B", start: "2026-01-01 09:11:00", duration: 40 },
            { id: 4, title: "C", start: "2026-01-01 09:12:00", duration: 300 },
        ],
        []
    );
    const awayBlocks = buildTimelineBlocks(withAway, { minEventDuration: 120 });
    expect(awayBlocks.length).toBe(3);
    expect(awayBlocks[0].duration).toBe(40);
    expect(awayBlocks[1].isAway).toBe(true);
    expect(awayBlocks[2].name).toBe("C");
    expect(awayBlocks[2].activities.length).toBe(2);
});

test("R14.4/R14.5: taking a row learns one matching per key and scores wait for the next load", () => {
    const viewer = new FrequencyViewerConfig(storage, () => 1000000);
    viewer.learn(["template:X", "match:2"], { project_id: 10, task_id: 20 }, 55, "Coding");
    expect(viewer.activeMatchings().length).toBe(0);
    expect(viewer.matchings.length).toBe(0);
    expect(viewer.computeScores().size).toBe(0);
    viewer.applyPending();
    expect(viewer.matchings.length).toBe(2);
    expect(viewer.pending.length).toBe(0);
    expect(viewer.computeScores().size).toBeGreaterThan(0);
    const reloaded = new FrequencyViewerConfig(storage, () => 1000000);
    expect(reloaded.matchings.length).toBe(2);
});

test("R14.5: undo before the next load drops only the pending matching", () => {
    const viewer = new FrequencyViewerConfig(storage, () => 1000000);
    viewer.learn(["template:X"], { project_id: 10, task_id: 20 }, 55, "Coding");
    viewer.forgetPending(["template:X"], { project_id: 10, task_id: 20 }, 55);
    viewer.applyPending();
    expect(viewer.matchings.length).toBe(0);
});

test("R14.6: missing targets and null titles are skipped but kept; deleted timesheet removal reports counting", () => {
    const viewer = new FrequencyViewerConfig(storage, () => 1000000);
    viewer.learn(["template:X"], { project_id: 10, task_id: 20 }, 55, "Coding");
    viewer.applyPending();
    const missing = (entry, target) => target.project_id === 99;
    expect(viewer.computeScores(missing).size).toBe(0);
    expect(viewer.matchings.length).toBe(1);
    expect(viewer.computeScores((entry, target) => target.project_id === 10).size).toBeGreaterThan(0);
    expect(viewer.removeTimesheet(55)).toBe(true);
    expect(viewer.removeTimesheet(99)).toBe(false);

    const nullTitle = new FrequencyViewerConfig(new MemoryStorage(), () => 1000000);
    nullTitle.pending.push({ key: "k", target: { project_id: 1 }, date: 999999, suggestionTitle: null });
    nullTitle.applyPending();
    expect(nullTitle.activeMatchings().length).toBe(0);
});

test("R14.7: hidden records stay hidden only while their timesheet is in the day's list", () => {
    const taken = { "key|name": 55 };
    expect(recordsHiddenByTimesheets(taken, [55]).has("key|name")).toBe(true);
    expect(recordsHiddenByTimesheets(taken, [56]).has("key|name")).toBe(false);
    expect(recordsHiddenByTimesheets(taken, []).has("key|name")).toBe(false);
});

test("R15: take conditions require a timesheet-enabled project and a non-unmatched group", () => {
    expect(suggestionCanTake({ target: { project_id: false, task_id: 20 }, groupKey: "p0:t20" })).toBe(
        false
    );
    expect(
        suggestionCanTake(
            { target: { project_id: 10, task_id: 20 }, groupKey: "p10:t20" },
            { 10: { allow_timesheets: true } }
        )
    ).toBe(true);
    expect(
        suggestionCanTake(
            { target: { project_id: 10, task_id: 20 }, groupKey: "p10:t20" },
            { 10: { allow_timesheets: false } }
        )
    ).toBe(false);
    expect(suggestionCanTake({ target: {}, groupKey: "unmatched" })).toBe(false);
});

test("R14.1/R14.4: suggestions group by target key and carry the gathered rule keys", () => {
    const activities = resolveActivities(
        [
            { id: 1, title: "VSCode", start: "2026-01-01 09:00:00", duration: 1800, url: "code" },
            { id: 2, title: "VSCode", start: "2026-01-01 09:30:00", duration: 300, url: "code" },
        ],
        RULES
    );
    const blocks = buildTimelineBlocks(activities, { minEventDuration: 120 });
    const rows = buildSuggestions(blocks, { 10: { allow_timesheets: true } });
    expect(rows.length).toBe(1);
    expect(rows[0].groupKey).toBe("p10:t20");
    expect(rows[0].keys).toInclude("template:Coding in {name}");
});

test("R18.1: the sample plugin caps projects and tasks and produces nothing without a project", async () => {
    const calls = { project: [], task: [] };
    const orm = {
        async searchRead(model, domain, fields, options) {
            if (model === "project.project") {
                calls.project.push(options);
                return [{ id: 1, name: "P1" }];
            }
            calls.task.push(options);
            return [{ id: 5, name: "T5", project_id: [1, "P1"] }];
        },
    };
    const records = await loadFakeEventRecords(orm);
    expect(calls.project[0].limit).toBe(MAX_FAKE_PROJECTS);
    expect(calls.task[0].limit).toBe(MAX_FAKE_TASKS);
    expect(buildFakeProjectEvents(records).length).toBe(2);
    expect(buildFakeProjectEvents({ projects: [], tasks: [] }).length).toBe(0);
    expect(shouldPopulateRandomFakeActivity({ projects: [], tasks: [] })).toBe(false);
});
