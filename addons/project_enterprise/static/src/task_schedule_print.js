// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { registry } from "@web/core/registry";

/**
 * Bridge between the cog menu print entry and the controller of the timeline
 * or calendar view actually on screen: a view registers its print routine
 * while it is mounted and the cog item calls whichever routine was registered
 * last. Two views never share the screen, so the stack always answers with
 * the view the user is looking at.
 */
export const taskSchedulePrinter = {
    current: null,
    register(print) {
        const previous = this.current;
        this.current = print;
        return () => {
            if (this.current === print) {
                this.current = previous;
            }
        };
    },
};

/** Cog menu entry printing the visible task schedule (Gantt and calendars). */
export class PrintTaskScheduleCogItem extends Component {
    static template = "project_enterprise.PrintTaskScheduleCogItem";
    static components = { DropdownItem };

    onPrintClick() {
        taskSchedulePrinter.current?.();
    }
}

/**
 * The scale the view currently draws: calendars keep their scale under
 * `scaleOf-…`, the Gantt its range kind under `rangeOf-…`. A stored "day"
 * hides the entry — the printout works on the week and month scales only —
 * while nothing stored means the default scale, which is never the day one.
 */
function storedScaleIsDay(env) {
    const viewId = env.config?.viewId;
    if (!viewId) {
        return false;
    }
    const key = env.config.viewType === "calendar"
        ? `scaleOf-viewId-${viewId}`
        : `rangeOf-viewId-${viewId}`;
    return browser.localStorage.getItem(key) === "day";
}

export const printTaskScheduleCogMenuItem = {
    Component: PrintTaskScheduleCogItem,
    isDisplayed: (env) =>
        env.searchModel?.resModel === "project.task" &&
        ["gantt", "calendar"].includes(env.config?.viewType) &&
        !storedScaleIsDay(env),
};

const taskScheduleCogMenu = registry.category("cogMenu");
taskScheduleCogMenu.add(
    "project_enterprise_task_schedule_print",
    printTaskScheduleCogMenuItem,
);