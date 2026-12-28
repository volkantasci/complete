// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onMounted, onPatched, onWillDestroy, proxy, signal } from "@odoo/owl";
import { useCommand } from "@web/core/commands/command_hook";
import { useHotkey } from "@web/core/hotkeys/hotkey_hook";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { user } from "@web/core/user";
import { executeButtonCallback } from "@web/views/view_button/view_button_hook";
import {
    formatCompactHhMm,
    formatHhMmSs,
    formatSessionHhMm,
    parseDurationToSeconds,
} from "../services/timesheet_timer_service";

function todayIso() {
    const d = new Date();
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
}

export class TimesheetSystray extends Component {
    static template = "timesheet_grid.TimesheetSystray";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.ui = useService("ui");
        this.timer = useService("static_timesheet_timer");
        this.cache = useService("timesheet_systray_cache");

        this.descInputRef = signal.ref();
        this.todayListRef = signal.ref();

        this.state = proxy({
            open: false,
            saving: false,
            description: "",
            projectId: false,
            projectName: "",
            taskId: false,
            taskName: "",
            projectQuery: "",
            projectMenuOpen: false,
            projectChoices: [],
            taskQuery: "",
            taskMenuOpen: false,
            taskChoices: [],
            editingDuration: false,
            durationDraft: "",
            // Inline edit card for an entry in Today's list
            editingLineId: null,
            copying: false,
            editLineDraft: {
                name: "",
                projectId: false,
                projectName: "",
                taskId: false,
                taskName: "",
                durationText: "",
            },
        });

        this._tickInterval = null;
        this._shouldFocusDesc = false;
        this._onDocClick = (ev) => {
            if (this.state.open && !ev.target.closest(".o_ts_systray_wrap")) {
                this.closePopover();
            }
        };

        useHotkey("shift+r", () => this.togglePopover());
        useCommand(
            _t("Open Timesheets Timer"),
            () => this.togglePopover(),
            { hotkey: "alt+shift+r", category: "smart_action" }
        );

        onMounted(() => {
            document.addEventListener("click", this._onDocClick);
            this._tickInterval = window.setInterval(() => {
                this.timer.tick();
            }, 1000);
        });

        onPatched(() => {
            if (this._shouldFocusDesc) {
                const el = this.descInputRef();
                if (el) {
                    this._shouldFocusDesc = false;
                    el.focus();
                }
            }
        });

        onWillDestroy(() => {
            document.removeEventListener("click", this._onDocClick);
            if (this._tickInterval) {
                window.clearInterval(this._tickInterval);
            }
        });
    }

    get isVisible() {
        return this.timer.state.visible;
    }

    get isMobile() {
        return Boolean(this.ui && this.ui.isSmall);
    }

    get isSessionActive() {
        return this.timer.state.sessionActive;
    }

    get greetingName() {
        // R10: greet the employee when the user has one, otherwise the user's own name.
        return this.employeeName || (user.name ? String(user.name) : "");
    }

    get employeeName() {
        const emp = this.cache.state.employeeData || this.timer.state.employeeData;
        return (emp && emp.name) || "";
    }

    get dailyWorkingHours() {
        const emp = this.cache.state.employeeData || this.timer.state.employeeData;
        return Number((emp && emp.daily_working_hours) || 0);
    }

    get isFullyFlexible() {
        const emp = this.cache.state.employeeData || this.timer.state.employeeData;
        return Boolean(emp && emp.is_fully_flexible);
    }

    get displayAssistant() {
        return Boolean(this.cache.state.displayAssistant || this.timer.state.displayAssistant);
    }

    get timesheetsToday() {
        return this.cache.state.timesheetsToday || [];
    }

    get totalTodayHours() {
        return this.timesheetsToday.reduce((acc, row) => acc + Number(row.unit_amount || 0), 0);
    }

    get formattedTotalToday() {
        return formatCompactHhMm(this.totalTodayHours);
    }

    get formattedDailyTarget() {
        return formatCompactHhMm(this.dailyWorkingHours);
    }

    get totalTodayToneClass() {
        if (this.isFullyFlexible || this.dailyWorkingHours <= 0) {
            return "text-success";
        }
        return this.totalTodayHours >= this.dailyWorkingHours - 1e-6 ? "text-success" : "text-danger";
    }

    get liveDurationText() {
        if (this.state.editingDuration) {
            return this.state.durationDraft;
        }
        return formatHhMmSs(this.timer.getElapsedSeconds());
    }

    get sessionsToday() {
        return this.timer.state.sessionsToday || [];
    }

    get totalSessionFormatted() {
        return formatSessionHhMm(this.timer.getTotalSessionSecondsToday());
    }

    formatRowDuration(hours) {
        return formatCompactHhMm(hours);
    }

    formatIntervalDur(secs) {
        return formatSessionHhMm(secs);
    }

    async togglePopover() {
        if (!this.isVisible) {
            return;
        }
        if (this.state.open) {
            this.closePopover();
            return;
        }
        this.state.open = true;
        this.state.editingLineId = null;
        this.state.projectMenuOpen = false;
        this.state.taskMenuOpen = false;
        await this.cache.refresh();
        await this._applyPrefill();
        if (this.cache.state.roundingValues) {
            this.timer.state.roundingValues = this.cache.state.roundingValues;
        }
        if (this.isSessionActive) {
            this._shouldFocusDesc = true;
            await this.loadProjectChoices("");
        }
    }

    closePopover() {
        this.state.open = false;
        this.state.projectMenuOpen = false;
        this.state.taskMenuOpen = false;
        this.state.editingLineId = null;
    }

    async onStartSession() {
        this.timer.startSession();
        this._shouldFocusDesc = true;
        const defProj = this.timer.state.defaultValues && this.timer.state.defaultValues.project_id;
        if (!this.state.projectId && Array.isArray(defProj) && defProj[0]) {
            await this.selectProject(defProj[0], defProj[1]);
        }
        await this.loadProjectChoices("");
    }

    onEndSession() {
        this.timer.endSession();
        this.state.editingLineId = null;
    }

    onOpenAssistant() {
        this.closePopover();
        this.action.doAction("timesheet_grid.action_timesheet_assistant");
    }

    async loadProjectChoices(query = "") {
        const pairs = await this.orm.call(
            "project.project",
            "name_search",
            [],
            {
                name: query,
                domain: [["allow_timesheets", "=", true], ["is_template", "=", false]],
                limit: 12,
                context: { timesheet_timer_search: true },
            }
        );
        this.state.projectChoices = pairs || [];
    }

    async loadTaskChoices(query = "") {
        if (!this.state.projectId) {
            this.state.taskChoices = [];
            return;
        }
        const pairs = await this.orm.call(
            "project.task",
            "name_search",
            [],
            {
                name: query,
                domain: [
                    ["project_id", "=", this.state.projectId],
                    ["allow_timesheets", "=", true],
                    ["state", "not in", ["1_done", "1_canceled"]],
                ],
                limit: 12,
                context: { timesheet_timer_search: true },
            }
        );
        this.state.taskChoices = pairs || [];
    }

    async onProjectFocus() {
        this.state.projectMenuOpen = true;
        this.state.taskMenuOpen = false;
        this.state.projectQuery = this.state.projectName;
        await this.loadProjectChoices("");
    }

    async onProjectInput(ev) {
        this.state.projectQuery = ev.target.value;
        this.state.projectMenuOpen = true;
        if (!ev.target.value.trim()) {
            this.state.projectId = false;
            this.state.projectName = "";
            this.state.taskId = false;
            this.state.taskName = "";
        }
        await this.loadProjectChoices(this.state.projectQuery);
    }

    async selectProject(id, name) {
        this.state.projectId = id;
        this.state.projectName = name;
        this.state.projectQuery = name;
        this.state.projectMenuOpen = false;
        this.state.taskId = false;
        this.state.taskName = "";
        this.state.taskQuery = "";

        // R11: Auto-prefill user's most recently timesheeted task on this project within last month
        const cutoff = new Date();
        cutoff.setDate(cutoff.getDate() - 31);
        const cutoffIso = cutoff.toISOString().slice(0, 10);
        const recent = await this.orm.searchRead(
            "account.analytic.line",
            [
                ["project_id", "=", id],
                ["date", ">=", cutoffIso],
            ],
            ["task_id"],
            { order: "write_date desc, id desc", limit: 1 }
        );
        if (recent && recent[0] && Array.isArray(recent[0].task_id)) {
            this.state.taskId = recent[0].task_id[0];
            this.state.taskName = recent[0].task_id[1];
            this.state.taskQuery = recent[0].task_id[1];
        }
        await this.loadTaskChoices("");
    }

    async onTaskFocus() {
        if (!this.state.projectId) {
            return;
        }
        this.state.taskMenuOpen = true;
        this.state.projectMenuOpen = false;
        this.state.taskQuery = this.state.taskName;
        await this.loadTaskChoices("");
    }

    async onTaskInput(ev) {
        this.state.taskQuery = ev.target.value;
        this.state.taskMenuOpen = true;
        if (!ev.target.value.trim()) {
            this.state.taskId = false;
            this.state.taskName = "";
        }
        await this.loadTaskChoices(this.state.taskQuery);
    }

    selectTask(id, name) {
        this.state.taskId = id;
        this.state.taskName = name;
        this.state.taskQuery = name;
        this.state.taskMenuOpen = false;
    }

    onDurationFocus(ev) {
        this.timer.pauseForManualInput();
        this.state.editingDuration = true;
        this.state.durationDraft = formatHhMmSs(this.timer.getElapsedSeconds());
        window.requestAnimationFrame(() => ev.target && ev.target.select());
    }

    onDurationInput(ev) {
        this.state.durationDraft = ev.target.value;
    }

    onDurationBlur() {
        if (!this.state.editingDuration) {
            return;
        }
        const initialText = formatHhMmSs(this.timer.getElapsedSeconds());
        const draft = this.state.durationDraft;
        this.state.editingDuration = false;
        const wasEdited = draft.trim() !== initialText.trim();
        try {
            const secs = parseDurationToSeconds(draft);
            this.timer.resumeFromManualInput(secs, wasEdited);
        } catch {
            this.timer.resumeFromManualInput(this.timer.getElapsedSeconds(), false);
        }
    }

    onFormKeydown(ev) {
        if ((ev.ctrlKey || ev.metaKey) && ev.key === "Enter") {
            ev.preventDefault();
            this.onCreateEntry();
        } else if (ev.altKey && ev.key.toLowerCase() === "s") {
            ev.preventDefault();
            this.onCreateEntry();
        } else if (ev.altKey && ev.key.toLowerCase() === "j") {
            ev.preventDefault();
            this.onResetForm();
        }
    }

    onDescKeydown(ev) {
        if (ev.key === "Enter" && !ev.ctrlKey && !ev.metaKey) {
            ev.preventDefault();
            this.onCreateEntry();
        } else {
            this.onFormKeydown(ev);
        }
    }

    async onCreateEntry() {
        if (this.state.saving) {
            return;
        }
        if (this.state.editingDuration) {
            this.onDurationBlur();
        }
        if (!this.state.projectId) {
            this.notification.add(_t("Select a project before saving the timesheet entry."), {
                type: "warning",
            });
            return;
        }
        const hours = this.timer.computeSaveHours();
        this.state.saving = true;
        try {
            const vals = {
                name: (this.state.description || "").trim() || "/",
                project_id: this.state.projectId,
                task_id: this.state.taskId || false,
                date: todayIso(),
                unit_amount: hours,
            };
            await this.orm.create("account.analytic.line", [vals]);
            this.timer.resetTimer();
            this.state.description = "";
            await this.cache.refresh();
            this.env.bus.trigger("timesheet_grid:reload");
        } finally {
            this.state.saving = false;
        }
    }

    onResetForm() {
        this.timer.resetTimer();
        this.state.description = "";
        this.state.projectId = false;
        this.state.projectName = "";
        this.state.projectQuery = "";
        this.state.taskId = false;
        this.state.taskName = "";
        this.state.taskQuery = "";
    }

    async onCopyRowTimer(ev, row) {
        ev.stopPropagation();
        // R12: ignore a second copy while one is in progress.
        if (this.state.copying) {
            return;
        }
        this.state.copying = true;
        try {
            await executeButtonCallback(this.todayListRef(), () => this._doCopyRowTimer(row));
        } catch {
            // The RPC layer already reports the failure; keep the timer and list usable.
        } finally {
            this.state.copying = false;
        }
    }

    async _doCopyRowTimer(row) {
        // Save any in-progress draft with project & elapsed > 0 before starting fresh timer
        if (this.state.projectId && this.timer.getElapsedSeconds() > 0) {
            await this.onCreateEntry();
        } else {
            this.timer.resetTimer();
        }
        this.state.description = "";
        if (Array.isArray(row.project_id) && row.project_id[0]) {
            this.state.projectId = row.project_id[0];
            this.state.projectName = row.project_id[1];
            this.state.projectQuery = row.project_id[1];
        }
        if (Array.isArray(row.task_id) && row.task_id[0]) {
            this.state.taskId = row.task_id[0];
            this.state.taskName = row.task_id[1];
            this.state.taskQuery = row.task_id[1];
        } else {
            this.state.taskId = false;
            this.state.taskName = "";
            this.state.taskQuery = "";
        }
        await this.loadTaskChoices("");
        this._shouldFocusDesc = true;
    }

    openInlineEdit(row) {
        if (this.state.copying) {
            return;
        }
        if (row.validated) {
            return;
        }
        this.state.editingLineId = row.id;
        // R10.4: the active timesheet identifier is scoped per database/user.
        this.timer.setActiveTimesheet?.(row.id);
        this.state.editLineDraft = {
            name: row.name || "",
            projectId: Array.isArray(row.project_id) ? row.project_id[0] : false,
            projectName: Array.isArray(row.project_id) ? row.project_id[1] : "",
            taskId: Array.isArray(row.task_id) ? row.task_id[0] : false,
            taskName: Array.isArray(row.task_id) ? row.task_id[1] : "",
            durationText: formatCompactHhMm(row.unit_amount),
        };
    }

    cancelInlineEdit() {
        this.state.editingLineId = null;
        this.timer.setActiveTimesheet?.(false);
    }

    async saveInlineEdit(row) {
        let secs;
        try {
            secs = parseDurationToSeconds(this.state.editLineDraft.durationText);
        } catch {
            this.notification.add(_t("Please enter a valid duration."), { type: "warning" });
            return;
        }
        const hours = Math.round((secs / 3600) * 10000) / 10000;
        await this.orm.write("account.analytic.line", [row.id], {
            name: (this.state.editLineDraft.name || "").trim() || "/",
            unit_amount: hours,
        });
        this.state.editingLineId = null;
        this.timer.setActiveTimesheet?.(false);
        await this.cache.refresh();
        this.env.bus.trigger("timesheet_grid:reload");
    }

    async deleteInlineEdit(row) {
        await this.orm.unlink("account.analytic.line", [row.id]);
        this.state.editingLineId = null;
        this.timer.setActiveTimesheet?.(false);
        await this.cache.refresh();
        this.env.bus.trigger("timesheet_grid:reload");
    }

    async _applyPrefill() {
        // R11: the last visited task is validated by the server; when the server drops
        // a stale prefill on a new record, clear the stored value unless a newer one
        // was stored after it was read.
        const taskId = this.cache.readPrefill ? this.cache.readPrefill() : null;
        if (!taskId) {
            return;
        }
        let prefill = null;
        try {
            const fields = ["task_id", "project_id"];
            prefill = await this.orm.call("account.analytic.line", "default_get", [fields], {
                context: { timesheet_systray_prefill: { task_id: taskId } },
            });
        } catch {
            prefill = null;
        }
        if (prefill && prefill.task_id) {
            if (!this.state.taskId) {
                const name = prefill.task_id[1] || "";
                this.state.taskId = prefill.task_id[0];
                this.state.taskName = name;
                this.state.taskQuery = name;
            }
        } else if (this.cache.discardStalePrefill) {
            this.cache.discardStalePrefill();
        }
    }
}

registry.category("systray").add(
    "timesheet_grid.timesheet_systray",
    { Component: TimesheetSystray },
    { sequence: 70 }
);
