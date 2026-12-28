// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module **/

/** R18.1: limits of the sample/fake event plugin used when no activity tracker is installed. */
export const MAX_FAKE_PROJECTS = 10;
export const MAX_FAKE_TASKS = 100;

export function fakeEventProjectDomain() {
    return [
        ["allow_timesheets", "=", true],
        ["is_template", "=", false],
    ];
}

export function fakeEventTaskDomain(projectIds) {
    return [
        ["project_id", "in", projectIds || []],
        ["is_template", "=", false],
    ];
}

/**
 * Load the limited project/task fixture for fake events.
 * Reads at most ten timesheet-enabled non-template projects and at most one
 * hundred non-template tasks of those projects; when no project qualifies it
 * returns no project fake events (the random fake activity population is skipped
 * for the project branch by the caller).
 */
export async function loadFakeEventRecords(orm, domain) {
    const projectDomain = domain || fakeEventProjectDomain();
    const projects = await orm.searchRead(
        "project.project",
        projectDomain,
        ["name", "allow_timesheets", "is_template"],
        { limit: MAX_FAKE_PROJECTS }
    );
    if (!projects.length) {
        return { projects: [], tasks: [] };
    }
    const projectIds = projects.map((p) => p.id);
    const tasks = await orm.searchRead(
        "project.task",
        fakeEventTaskDomain(projectIds),
        ["name", "project_id"],
        { limit: MAX_FAKE_TASKS }
    );
    return { projects, tasks };
}

/** Build the fake project events; empty when no project qualifies (R18.1). */
export function buildFakeProjectEvents({ projects, tasks }) {
    if (!projects || !projects.length) {
        return [];
    }
    const tasksByProject = new Map();
    for (const task of tasks || []) {
        const projectId = Array.isArray(task.project_id) ? task.project_id[0] : task.project_id;
        if (!projectId) {
            continue;
        }
        if (!tasksByProject.has(projectId)) {
            tasksByProject.set(projectId, []);
        }
        tasksByProject.get(projectId).push(task);
    }
    const events = [];
    for (const project of projects) {
        events.push({
            title: project.name,
            project_id: [project.id, project.name],
            task_id: false,
            kind: "fake_project",
        });
        for (const task of tasksByProject.get(project.id) || []) {
            events.push({
                title: task.name,
                project_id: [project.id, project.name],
                task_id: [task.id, task.name],
                kind: "fake_project",
            });
        }
    }
    return events;
}

/** Populate random fake activity only when the project branch produced events. */
export function shouldPopulateRandomFakeActivity(records) {
    return Boolean(records && records.projects && records.projects.length);
}
