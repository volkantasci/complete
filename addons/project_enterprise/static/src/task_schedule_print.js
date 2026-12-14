// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, proxy } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { registry } from "@web/core/registry";

/**
 * Bridge between the cog menu print entry and the controller of the timeline
 * or calendar view actually on screen. Each mounted controller registers both
 * its print callback and a live scale predicate so switching to Day scale
 * immediately hides the cog menu Print action without a reload.
 */
export const taskSchedulePrinter = {
    state: proxy({ revision: 0 }),
    current: null,
    isDayScale: null,
    register(print, isDayScale = null) {
        const previousPrint = this.current;
        const previousScale = this.isDayScale;
        this.current = print;
        this.isDayScale = isDayScale;
        this.state.revision += 1;
        return () => {
            if (this.current === print) {
                this.current = previousPrint;
                this.isDayScale = previousScale;
                this.state.revision += 1;
            }
        };
    },
    notify() {
        this.state.revision += 1;
    },
};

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

/** Cog menu entry printing the visible task schedule (Gantt and calendars). */
export class PrintTaskScheduleCogItem extends Component {
    static template = "project_enterprise.PrintTaskScheduleCogItem";
    static components = { DropdownItem };

    get isVisible() {
        // Touch reactive revision so Owl re-evaluates whenever controller state shifts.
        void taskSchedulePrinter.state.revision;
        if (typeof taskSchedulePrinter.isDayScale === "function") {
            return !taskSchedulePrinter.isDayScale();
        }
        return !storedScaleIsDay(this.env);
    }

    onPrintClick() {
        taskSchedulePrinter.current?.();
    }
}

export const printTaskScheduleCogMenuItem = {
    Component: PrintTaskScheduleCogItem,
    isDisplayed: (env) =>
        env.searchModel?.resModel === "project.task" &&
        ["gantt", "calendar"].includes(env.config?.viewType),
};

const taskScheduleCogMenu = registry.category("cogMenu");
taskScheduleCogMenu.add(
    "project_enterprise_task_schedule_print",
    printTaskScheduleCogMenuItem,
);
