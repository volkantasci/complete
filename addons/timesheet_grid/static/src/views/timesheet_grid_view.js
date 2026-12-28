// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillDestroy, onWillStart, proxy, useProps } from "@odoo/owl";
import { AvatarCard } from "@mail/core/web/avatar_card/avatar_card";
import { usePopover } from "@web/core/popover/popover_hook";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { GridController } from "@web_grid/grid_controller";
import { GridModel, addDaysIso, addMonthsIso, isoToday } from "@web_grid/grid_model";
import { gridView } from "@web_grid/grid_view";

const gridComponents = registry.category("grid_components");

// Register Timesheets-specific grid components per model.md
if (!gridComponents.contains("timesheet_uom")) {
    gridComponents.add("timesheet_uom", {
        kind: "measure",
        dynamicUom: true,
        formatter: (val, opts = {}) => gridComponents.get("float_time").formatter(val, opts),
        parser: (raw, opts = {}) => gridComponents.get("float_time").parser(raw, opts),
    });
}
if (!gridComponents.contains("timesheet_many2one")) {
    gridComponents.add("timesheet_many2one", {
        kind: "row",
        clickable: true,
    });
}
if (!gridComponents.contains("timesheet_many2one_avatar_employee")) {
    gridComponents.add("timesheet_many2one_avatar_employee", {
        kind: "section",
        avatar: true,
    });
}

export class CompleteTimesheetGridModel extends GridModel {
    async fetchExtraData({ matrix, sectionField, rowFields, startDate, endDate, domain, context }) {
        const extra = {
            carryOverRows: [],
            userDailyHours: {},
            userLastValidatedDate: false,
            employeeDailyHours: {},
            employeePeriodStats: {},
            employeeLastValidatedDates: {},
        };

        const isMyTimesheets = Boolean(context && context.is_my_timesheets);
        const isEmployeeSection = Boolean(sectionField && sectionField.name === "employee_id");
        const secIds = (matrix && matrix.section_ids) || [];

        const promises = [];

        if (isMyTimesheets) {
            promises.push(
                this.orm
                    .call("res.users", "get_daily_working_hours", [startDate, endDate], { context })
                    .then((res) => {
                        extra.userDailyHours = res || {};
                    })
                    .catch(() => {})
            );
            promises.push(
                this.orm
                    .call("res.users", "get_last_validated_timesheet_date", [], { context })
                    .then((res) => {
                        extra.userLastValidatedDate = res || false;
                    })
                    .catch(() => {})
            );
        }

        if (isEmployeeSection && secIds.length) {
            promises.push(
                this.orm
                    .call("hr.employee", "get_daily_working_hours", [secIds, startDate, endDate], {
                        context,
                    })
                    .then((res) => {
                        extra.employeeDailyHours = res || {};
                    })
                    .catch(() => {})
            );
            promises.push(
                this.orm
                    .call(
                        "hr.employee",
                        "get_timesheet_and_working_hours_for_employees",
                        [secIds, startDate, endDate],
                        { context }
                    )
                    .then((res) => {
                        extra.employeePeriodStats = res || {};
                    })
                    .catch(() => {})
            );
            promises.push(
                this.orm
                    .call("hr.employee", "get_last_validated_timesheet_date", [secIds], { context })
                    .then((res) => {
                        extra.employeeLastValidatedDates = res || {};
                    })
                    .catch(() => {})
            );
        }

        // R7: Carry-over previous week & assigned favorite tasks on personal / group_expand grids
        if (context && context.group_expand && !isEmployeeSection) {
            promises.push(
                this.orm
                    .call(
                        "account.analytic.line",
                        "get_grid_carryover_rows",
                        [domain || [], rowFields.map((r) => r.name), startDate, endDate],
                        { context }
                    )
                    .then((res) => {
                        extra.carryOverRows = Array.isArray(res) ? res : [];
                    })
                    .catch(() => {})
            );
        }

        await Promise.all(promises);
        return extra;
    }
}

export class CompleteTimesheetToValidateGridModel extends CompleteTimesheetGridModel {
    getInitialAnchor(context = {}) {
        if (context.grid_anchor) {
            return String(context.grid_anchor).slice(0, 10);
        }
        const today = isoToday();
        const range = this.activeRange;
        if (range && range.span === "month") {
            return addMonthsIso(today, -1);
        }
        if (range && range.span === "day") {
            return addDaysIso(today, -1);
        }
        return addDaysIso(today, -7);
    }
}

export class CompleteTimesheetGridController extends GridController {
    static Model = CompleteTimesheetGridModel;

    setup() {
        super.setup();
        this.tsUom = useService("timesheet_grid_uom");
        this.avatarCard = usePopover(AvatarCard, { closeOnClickAway: true });

        this._onExternalReload = () => {
            this.model.load({ ...this._reloadParams(), keepAnchor: true });
        };
        this.env.bus.addEventListener("timesheet_grid:reload", this._onExternalReload);
        onWillDestroy(() => {
            this.env.bus.removeEventListener("timesheet_grid:reload", this._onExternalReload);
        });
    }

    formatValue(val, opts = {}) {
        if (this.props.archInfo.measureWidget === "timesheet_uom") {
            return this.tsUom.format(val, opts);
        }
        return super.formatValue(val, opts);
    }

    parseValue(rawText) {
        if (this.props.archInfo.measureWidget === "timesheet_uom") {
            return this.tsUom.parse(rawText);
        }
        return super.parseValue(rawText);
    }

    get rendererProps() {
        return {
            ...super.rendererProps,
            getCellMeta: this.getCellMeta.bind(this),
            getSectionMeta: this.getSectionMeta.bind(this),
            getColumnTotalMeta: this.getColumnTotalMeta.bind(this),
            getGrandTotalMeta: this.getGrandTotalMeta.bind(this),
            canInlineCreateSection: this.canInlineCreateSection.bind(this),
            onSectionAvatarClick: this.onSectionAvatarClick.bind(this),
        };
    }

    onOpenCreateDialog(opts = {}) {
        // Inject is_grid_modal so quick Add a Line modal hides the validation statusbar (S6)
        const origCtx = this.props.context || {};
        const prev = origCtx.is_grid_modal;
        origCtx.is_grid_modal = 1;
        try {
            super.onOpenCreateDialog(opts);
        } finally {
            if (prev === undefined) {
                delete origCtx.is_grid_modal;
            } else {
                origCtx.is_grid_modal = prev;
            }
        }
    }

    getCellMeta(row, colIdx) {
        const cell = row.cells[colIdx];
        const col = this.model.state.columns[colIdx];
        const isMy = Boolean(this.props.context && this.props.context.is_my_timesheets);
        const classParts = [];
        if (cell && (cell.value < 0 || (isMy && cell.value > 24))) {
            classParts.push("text-danger");
        }
        const readonly = Boolean(cell && cell.readonly);
        return {
            readonly,
            className: classParts.join(" "),
            isToday: col && col.isToday,
        };
    }

    getSectionMeta(section) {
        if (!section || !section.isSection || !section.sectionInfo) {
            return {};
        }
        if (section.sectionInfo.field !== "employee_id" || !section.sectionInfo.res_id) {
            return {};
        }
        const empId = section.sectionInfo.res_id;
        const extra = this.model.state.extra || {};
        const empDaily =
            (extra.employeeDailyHours &&
                (extra.employeeDailyHours[empId] || extra.employeeDailyHours[String(empId)])) ||
            {};
        const empStats =
            (extra.employeePeriodStats &&
                (extra.employeePeriodStats[empId] || extra.employeePeriodStats[String(empId)])) ||
            null;

        const isFullyFlex = Boolean(empDaily._fully_flexible);
        const isFlex = Boolean(empDaily._flexible);
        const cols = this.model.state.columns;

        const daily = cols.map((col, idx) => {
            const worked = Number(section.colTotals[idx] || 0);
            const unavail = this.model.isColumnUnavailable(col, empId);
            if (!col.isPastOrToday) {
                return { tone: null, forceVisible: false };
            }
            if (isFullyFlex || isFlex) {
                return { tone: worked > 0 ? "success" : null, forceVisible: false };
            }
            const expected = Number(empDaily[col.start] || 0);
            if (unavail || expected <= 0) {
                if (worked > 0) {
                    return { tone: "success", forceVisible: true };
                }
                return { tone: null, forceVisible: false };
            }
            if (worked >= expected - 1e-6) {
                return { tone: "success", forceVisible: true };
            }
            return { tone: "danger", forceVisible: true };
        });

        let expectedPeriod = 0;
        let workedPeriod = Number(section.total || 0);
        if (isFlex && !isFullyFlex) {
            expectedPeriod = Number(empDaily._target || 0);
        } else if (empStats && typeof empStats.units_to_work === "number") {
            expectedPeriod = Number(empStats.units_to_work || 0);
        } else {
            expectedPeriod = Object.entries(empDaily)
                .filter(([k]) => !k.startsWith("_"))
                .reduce((acc, [, v]) => acc + Number(v || 0), 0);
        }

        let badgeText = "";
        let badgeClass = "";
        let totalClass = "";
        // R16.1: show the indication whenever an allocation is defined and the difference
        // between worked and allocated hours is not zero (including a non-working day with
        // recorded time, where allocated is zero and the difference is positive).
        const hasAllocation =
            !isFullyFlex &&
            ((empStats && typeof empStats.units_to_work === "number") || expectedPeriod > 0);
        if (hasAllocation) {
            const diff = Math.round((workedPeriod - expectedPeriod) * 100) / 100;
            if (Math.abs(diff) >= 0.01) {
                badgeText = this.formatValue(diff, { signed: true });
                badgeClass = diff < 0 ? "text-danger" : "text-success";
            }
            if (expectedPeriod > 0) {
                totalClass =
                    workedPeriod >= expectedPeriod - 1e-6 ? "text-bg-success" : "text-bg-danger";
            }
        }

        return {
            avatarUrl: `/web/image/hr.employee.public/${empId}/avatar_128`,
            badgeText,
            badgeClass,
            daily,
            totalClass,
        };
    }

    getColumnTotalMeta(colIdx) {
        const isMy = Boolean(this.props.context && this.props.context.is_my_timesheets);
        if (!isMy) {
            return {};
        }
        const col = this.model.state.columns[colIdx];
        const worked = Number(this.model.state.colTotals[colIdx] || 0);
        const daily = (this.model.state.extra && this.model.state.extra.userDailyHours) || {};
        const isFullyFlex = Boolean(daily._fully_flexible);
        const isFlex = Boolean(daily._flexible);

        if (!col.isPastOrToday) {
            return { tone: null, showZero: false };
        }
        if (isFullyFlex || isFlex) {
            return { tone: worked > 0 ? "success" : null, showZero: false };
        }

        const unavail = this.model.isColumnUnavailable(col, false);
        const expected = Number(daily[col.start] || 0);
        if (unavail || expected <= 0) {
            if (worked > 0) {
                return {
                    tone: "success",
                    showZero: false,
                    overtimeText: this.formatValue(worked, { signed: true }),
                    overtimeTone: "success",
                };
            }
            return { tone: null, showZero: false };
        }

        const diff = Math.round((worked - expected) * 100) / 100;
        const tone = diff >= -1e-6 ? "success" : "danger";
        return {
            tone,
            showZero: false,
            overtimeText: Math.abs(diff) >= 0.01 ? this.formatValue(diff, { signed: true }) : "",
            overtimeTone: tone,
        };
    }

    getGrandTotalMeta() {
        const isMy = Boolean(this.props.context && this.props.context.is_my_timesheets);
        if (!isMy) {
            return { boxClass: "o_grid_grand_neutral" };
        }
        const daily = (this.model.state.extra && this.model.state.extra.userDailyHours) || {};
        if (daily._fully_flexible) {
            return { boxClass: "o_grid_grand_neutral" };
        }
        const worked = Number(this.model.state.grandTotal || 0);
        let expected = 0;
        if (daily._flexible) {
            expected = Number(daily._target || 0);
        } else {
            expected = this.model.state.columns
                .filter((c) => c.isPastOrToday)
                .reduce((acc, c) => acc + Number(daily[c.start] || 0), 0);
        }
        if (expected <= 0) {
            return {
                boxClass: worked > 0 ? "o_grid_grand_success" : "o_grid_grand_neutral",
            };
        }
        const diff = Math.round((worked - expected) * 100) / 100;
        const ok = diff >= -1e-6;
        return {
            boxClass: ok ? "o_grid_grand_success" : "o_grid_grand_danger",
            overtimeText: Math.abs(diff) >= 0.01 ? this.formatValue(diff, { signed: true }) : "",
            overtimeTone: ok ? "success" : "danger",
        };
    }

    canInlineCreateSection(section) {
        const extra = this.model.state.extra || {};
        const endDate = this.model.state.endDate;
        const today = isoToday();
        if (section && section.isSection && section.sectionInfo && section.sectionInfo.res_id) {
            const empId = section.sectionInfo.res_id;
            const locks = extra.employeeLastValidatedDates || {};
            const cutoff = locks[empId] || locks[String(empId)] || false;
            if (cutoff && endDate <= cutoff && endDate !== today) {
                return false;
            }
            return true;
        }
        const cutoff = extra.userLastValidatedDate;
        if (cutoff && endDate <= cutoff && endDate !== today) {
            return false;
        }
        return true;
    }

    onSectionAvatarClick(targetEl, section) {
        if (this.isMobile || !section || !section.sectionInfo || !section.sectionInfo.res_id) {
            return;
        }
        this.avatarCard.open(targetEl, {
            id: section.sectionInfo.res_id,
            model: "hr.employee.public",
        });
    }
}

export class CompleteTimesheetToValidateGridController extends CompleteTimesheetGridController {
    static Model = CompleteTimesheetToValidateGridModel;
}

const baseTimesheetGridView = {
    ...gridView,
    Controller: CompleteTimesheetGridController,
    Model: CompleteTimesheetGridModel,
};

const toValidateTimesheetGridView = {
    ...baseTimesheetGridView,
    Controller: CompleteTimesheetToValidateGridController,
    Model: CompleteTimesheetToValidateGridModel,
};

registry.category("views").add("timesheet_grid", baseTimesheetGridView);
registry.category("views").add("timesheet_grid_my_timesheets", baseTimesheetGridView);
registry.category("views").add("timesheet_to_validate_grid", toValidateTimesheetGridView);

// ---------------------------------------------------------------------------
// Validation Kanban View (`timesheet_validation_kanban`)
// ---------------------------------------------------------------------------
export class CompleteTimesheetValidationKanbanController extends KanbanController {
    static template = "timesheet_grid.TimesheetValidationKanbanView";

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.actionService = useService("action");
    }

    async onValidateKanban() {
        const ids = await this.orm.search(
            this.props.resModel,
            this.props.domain || [],
            { context: this.props.context || {} }
        );
        const res = await this.orm.call(
            this.props.resModel,
            "action_validate_timesheet",
            [ids],
            { context: this.props.context || {} }
        );
        if (res && typeof res === "object" && res.type) {
            await this.actionService.doAction(res);
        }
        await this.model.load();
    }
}

registry.category("views").add("timesheet_validation_kanban", {
    ...kanbanView,
    Controller: CompleteTimesheetValidationKanbanController,
});

// ---------------------------------------------------------------------------
// Timesheets Assistant Client Action (`timesheet_grid.assistant`)
// ---------------------------------------------------------------------------
export class TimesheetAssistantAction extends Component {
    static template = "timesheet_grid.TimesheetAssistantAction";
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = proxy({ rules: [], loading: true });

        onWillStart(async () => {
            try {
                this.state.rules = await this.orm.searchRead(
                    "aw.rule",
                    [],
                    ["name", "type", "regex", "project_id", "task_id", "applies_to", "threshold"],
                    { limit: 50 }
                );
            } catch {
                this.state.rules = [];
            } finally {
                this.state.loading = false;
            }
        });
    }

    openRules() {
        this.action.doAction("timesheet_grid.action_aw_rules_global");
    }

    openMyTimesheets() {
        this.action.doAction("hr_timesheet.act_hr_timesheet_line");
    }

    get title() {
        return _t("Timesheets Assistant");
    }
}

registry.category("actions").add("timesheet_grid.assistant", TimesheetAssistantAction);
