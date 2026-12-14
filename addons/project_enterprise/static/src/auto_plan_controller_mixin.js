// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { serializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { SelectCreateAutoPlanDialog } from "./auto_plan_dialog";

/**
 * Controller of the enterprise Task Gantt: adds the Auto Plan entry point on
 * top of Complete's timeline controller. Auto Plan hands every unscheduled
 * task of the current domain to the server-side topological scheduler and
 * answers with a sticky summary carrying a one-click Undo (spec W1).
 */
export class ProjectTaskGanttControllerMixin {
    /** Opens the enhanced selection dialog with the Auto Plan button. */
    openAutoPlanDialog() {
        const period = this.data?.period;
        const startField = this.model.config.startField;
        const stopField = this.model.config.stopField;
        const domain = [
            ...this.model.domain,
            [startField, "=", false],
            [stopField, "=", false],
        ];
        this.dialog.add(SelectCreateAutoPlanDialog, {
            title: _t("Auto Plan"),
            resModel: this.props.resModel,
            domain,
            context: this.model.context,
            noCreate: true,
            multiSelect: true,
            onSelected: () => {},
            onAutoPlan: (selectedIds) =>
                this.runAutoPlan(period, startField, stopField, selectedIds),
        });
    }

    async runAutoPlan(period, startField, stopField, selectedIds = []) {
        const domain = [
            ...this.model.domain,
            [startField, "=", false],
            [stopField, "=", false],
        ];
        const options = {};
        if (period?.start) {
            options.start = serializeDateTime(period.start);
        }
        const ids = selectedIds?.length
            ? selectedIds
            : await this.orm.search(this.props.resModel, domain, {
                  context: this.model.context,
              });
        if (!ids.length) {
            this.notification.add(_t("Nothing left to schedule."), { type: "info" });
            return;
        }
        const [warnings, oldVals] = await this.orm.call(
            this.props.resModel,
            "schedule_tasks",
            [ids, options],
            { context: this.model.context }
        );
        if (!this.model.disposed) {
            await this.model.reload();
        }
        this.showAutoPlanResult(warnings, oldVals);
    }

    showAutoPlanResult(warnings, oldVals) {
        const scheduled = warnings?.scheduled?.length || 0;
        const skipped = warnings?.no_window?.length || 0;
        const lines = warnings?.messages || [];
        let message = _t("%s task(s) scheduled.", scheduled);
        if (skipped) {
            message += " " + _t(
                "%s task(s) could not be placed before the horizon and were left unscheduled.",
                skipped
            );
        }
        const buttons = [];
        if (scheduled && oldVals && Object.keys(oldVals).length) {
            buttons.push({
                name: _t("Undo"),
                icon: "undo",
                onClick: async () => {
                    await this.orm.call(
                        this.props.resModel,
                        "action_rollback_auto_scheduling",
                        [oldVals],
                        { context: this.model.context }
                    );
                    if (!this.model.disposed) {
                        await this.model.reload();
                    }
                },
            });
        }
        this.notification.add(message + (lines.length ? `\n${lines.join("\n")}` : ""), {
            type: skipped ? "warning" : "success",
            sticky: true,
            buttons,
        });
    }

    /** Print the visible range as the landscape schedule PDF (week/month). */
    async onPrintTasks() {
        const period = this.data?.period;
        if (!period?.start || !period?.stop) {
            return;
        }
        // The day scale draws hour columns: a single-day grid carries no
        // useful printout, so the entry warns instead of printing (the
        // toolbar hides the button there as well).
        if (this.data.scaleId === "day") {
            this.notification.add(
                _t("Switch to the week or month scale to print the schedule."),
                { type: "warning" }
            );
            return;
        }
        const printableScale = this.data.scaleId === "week" ? "week" : "month";
        const action = await this.orm.call(
            this.props.resModel,
            "action_print_tasks",
            [
                serializeDateTime(period.start),
                serializeDateTime(period.stop),
                printableScale,
                this.model.domain,
            ],
            { context: this.model.context }
        );
        if (action) {
            await this.action.doAction(action);
        } else {
            this.notification.add(
                _t("No scheduled task falls in the printed range."),
                { type: "warning" }
            );
        }
    }
}