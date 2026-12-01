// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { onWillStart, proxy } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { Domain } from "@web/core/domain";
import { serializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { calendarView } from "@web/views/calendar/calendar_view";
import { CalendarController } from "@web/views/calendar/calendar_controller";
import { CalendarFilterSection } from "@web/views/calendar/calendar_filter_section/calendar_filter_section";
import { CalendarModel } from "@web/views/calendar/calendar_model";
import { CalendarSidePanel } from "@web/views/calendar/calendar_side_panel/calendar_side_panel";
import { askRecurrenceScope } from "../../dialogs/recurrence_scope_dialog";

export class CompleteCalendarFilterSection extends CalendarFilterSection {
    getSortedFilters() {
        const sorted = super.getSortedFilters();
        if (this.section.fieldName === "resource_ids") {
            const openShifts = sorted.filter((f) => f.value === false);
            const others = sorted.filter((f) => f.value !== false);
            return [...openShifts, ...others];
        }
        return sorted;
    }
}

export class CompleteCalendarSidePanel extends CalendarSidePanel {
    static template = "planning.PlanningCalendarSidePanel";
    static components = {
        ...CalendarSidePanel.components,
        FilterSection: CompleteCalendarFilterSection,
    };

    setup() {
        super.setup();
        this.isManager = false;
        onWillStart(async () => {
            this.isManager = await user.hasGroup("planning.group_planning_manager");
        });
    }
}

export class CompleteCalendarModel extends CalendarModel {
    static services = [...CalendarModel.services, "dialog"];

    setup(params, services) {
        super.setup(params, services);
        this.dialog = services.dialog;
    }

    getLocalStorageScale() {
        if (this.uiService.isSmall) {
            return "day";
        }
        return super.getLocalStorageScale();
    }

    fetchFilters(resModel, fieldNames) {
        if (resModel === "planning.calendar.resource") {
            const includeSelf = Boolean(this.meta.context?.my_planning_action);
            return this.orm.call(
                resModel,
                "get_calendar_filters",
                [user.userId, fieldNames, includeSelf],
                { context: this.meta.context }
            );
        }
        return super.fetchFilters(resModel, fieldNames);
    }

    makeFilterRecord(filterInfo, previousFilter, rawRecord) {
        const filter = super.makeFilterRecord(filterInfo, previousFilter, rawRecord);
        if (filterInfo.fieldName === "resource_ids" && !filter.value) {
            filter.value = false;
            filter.label = _t("Open Shifts");
            filter.canRemove = false;
            filter.hasAvatar = false;
            filter.colorIndex = null;
        }
        return filter;
    }

    async loadFilterSection(fieldName, filterInfo, previousSection) {
        const section = await super.loadFilterSection(fieldName, filterInfo, previousSection);
        if (fieldName === "resource_ids") {
            const openFilters = section.filters.filter((f) => f.value === false);
            const otherFilters = section.filters.filter((f) => f.value !== false);
            section.filters = [...openFilters, ...otherFilters];
        }
        return section;
    }

    computeFiltersDomain(data) {
        const domain = [];
        for (const [fieldName, section] of Object.entries(data.filterSections || {})) {
            if (fieldName !== "resource_ids") {
                continue;
            }
            const active = section.filters.filter((f) => f.active);
            const hasOpen = active.some((f) => f.value === false);
            const resIds = active.filter((f) => f.value !== false).map((f) => f.value);
            if (!hasOpen && !resIds.length) {
                domain.push(["id", "=", 0]);
            } else if (hasOpen && resIds.length) {
                domain.push("|", ["resource_ids", "=", false], ["resource_ids", "in", resIds]);
            } else if (hasOpen) {
                domain.push(["resource_ids", "=", false]);
            } else {
                domain.push(["resource_ids", "in", resIds]);
            }
        }
        return domain;
    }

    async updateRecord(record, options = {}) {
        const rawRecord = this.buildRawRecord(record, options);
        delete rawRecord.name;
        const existing = this.records[record.id]?.rawRecord;
        if (existing?.recurrency_id) {
            const scope = await askRecurrenceScope(this.dialog, {
                title: _t("Edit Recurrent Shift"),
                body: _t("How would you like to apply this change to the recurring shift series?"),
                confirmLabel: _t("Confirm"),
                confirmClass: "btn-primary",
            });
            if (!scope) {
                await this.load();
                return;
            }
            await this.orm.call(
                this.meta.resModel,
                "action_address_recurrency",
                [[record.id], scope, rawRecord],
                { context: this.meta.context }
            );
            await this.load();
            return;
        }
        await super.updateRecord(record, options);
    }

    async unlinkRecord(recordId) {
        const existing = this.records[recordId]?.rawRecord;
        if (existing?.recurrency_id) {
            const scope = await askRecurrenceScope(this.dialog, {
                title: _t("Delete Recurrent Shift"),
                body: _t("Choose which recurring shifts you want to delete."),
                confirmLabel: _t("Delete"),
                confirmClass: "btn-danger",
            });
            if (!scope) {
                return;
            }
            await this.orm.call(this.meta.resModel, "action_unlink", [[recordId], scope], {
                context: this.meta.context,
            });
            await this.load();
            return;
        }
        await this.orm.call(this.meta.resModel, "action_unlink", [[recordId], "this"], {
            context: this.meta.context,
        });
        await this.load();
    }

    async scheduleEvent(eventId, date) {
        const data = this._getScheduleData(date);
        const startStr = data[this.meta.fieldMapping.date_start];
        const stopStr = data[this.meta.fieldMapping.date_stop];
        const result = await this.orm.call(
            this.meta.resModel,
            "assign_slot",
            [eventId, startStr, stopStr, {}],
            { context: this._getScheduleContext() }
        );
        await this.load();
        if (result?.ok) {
            const msg = result.partial ? _t("Shift partially scheduled") : _t("Shift scheduled");
            let undone = false;
            const close = this.notification.add(msg, {
                type: "success",
                buttons: [
                    {
                        name: _t("Undo"),
                        icon: "undo",
                        onClick: async () => {
                            if (undone) {
                                return;
                            }
                            undone = true;
                            close();
                            await this.orm.call(
                                this.meta.resModel,
                                "undo_assign_slot",
                                [result.undo],
                                { context: this._getScheduleContext() }
                            );
                            await this.load();
                        },
                    },
                ],
            });
        }
    }

    async unscheduleEvent(eventId) {
        await this.orm.call(this.meta.resModel, "action_unschedule", [[eventId]], {
            context: this._getUnscheduleContext(),
        });
        await this.load();
    }

    async multiCreateRecords(multiCreateData, dates) {
        const records = [];
        const values = await multiCreateData.record.getChanges();
        const timeRange = multiCreateData.timeRange;
        for (const date of dates) {
            const init = {};
            if (this.showMultiCreateTimeRange && timeRange) {
                init.start = date.plus(timeRange.start.toObject());
                init.end = date.plus(timeRange.end.toObject());
            } else {
                init.start = date;
            }
            const raw = this.buildRawRecord(init);
            records.push({ ...raw, ...values });
        }
        if (!records.length) {
            return [];
        }
        const created = await this.orm.call(
            this.meta.resModel,
            "create_batch_from_calendar",
            [records],
            { context: this.meta.context }
        );
        await this.load();
        return created;
    }
}

export class CompleteCalendarController extends CalendarController {
    static components = {
        ...CalendarController.components,
        CalendarSidePanel: CompleteCalendarSidePanel,
        Dropdown,
        DropdownItem,
    };

    setup() {
        super.setup();
        this.notification = useService("notification");
        this.planningState = proxy({ isManager: false });
        onWillStart(async () => {
            this.planningState.isManager = await user.hasGroup("planning.group_planning_manager");
        });
    }

    get editRecordDefaultDisplayText() {
        return _t("Add Shift");
    }

    get showCopyPrevious() {
        return this.planningState.isManager && this.model.scale === "week";
    }

    get showPublish() {
        return this.planningState.isManager && this.model.scale !== "year";
    }

    get showPrint() {
        return ["week", "month"].includes(this.model.scale);
    }

    async onPublish() {
        const range = this.model.visibleRange;
        if (!range?.start || !range?.end) {
            return;
        }
        await this.action.doAction("planning.planning_send_action", {
            additionalContext: {
                default_start_datetime: serializeDateTime(range.start),
                default_end_datetime: serializeDateTime(range.end),
                planning_send_domain: this.model.getBaseDomain(),
            },
            onClose: () => this.model.load(),
        });
    }

    async onCopyPreviousWeek() {
        const range = this.model.visibleRange;
        if (!range?.start) {
            return;
        }
        const [copiedIds, originalIds] = await this.orm.call(
            this.model.resModel,
            "action_copy_previous_week",
            [serializeDateTime(range.start), this.model.getBaseDomain()],
            { context: this.model.meta.context }
        );
        if (!copiedIds?.length) {
            this.notification.add(
                _t("There are no shifts to copy from the previous week, or they were already copied."),
                { type: "warning" }
            );
            return;
        }
        await this.model.load();
        let undone = false;
        const close = this.notification.add(
            _t("Previous week's shifts copied (%s).", copiedIds.length),
            {
                type: "success",
                buttons: [
                    {
                        name: _t("Undo"),
                        icon: "undo",
                        onClick: async () => {
                            if (undone) {
                                return;
                            }
                            undone = true;
                            close();
                            await this.orm.call(
                                this.model.resModel,
                                "action_rollback_copy_previous_week",
                                [copiedIds, originalIds],
                                { context: this.model.meta.context }
                            );
                            await this.model.load();
                        },
                    },
                ],
            }
        );
    }

    async onAutoPlan() {
        const range = this.model.visibleRange;
        const rangeDomain = range
            ? [
                  ["start_datetime", "<=", serializeDateTime(range.end)],
                  ["end_datetime", ">=", serializeDateTime(range.start)],
              ]
            : [];
        const fullDomain = Domain.and([this.model.getBaseDomain(), rangeDomain]).toList();
        const result = await this.orm.call(
            this.model.resModel,
            "auto_plan_ids",
            [fullDomain],
            { context: this.model.meta.context }
        );
        const assignedIds = result?.assigned_ids || [];
        if (!assignedIds.length) {
            this.notification.add(
                _t("No open shifts could be automatically assigned in this period."),
                { type: "warning" }
            );
            return;
        }
        await this.model.load();
        let undone = false;
        const close = this.notification.add(
            _t("%s shift(s) automatically planned.", assignedIds.length),
            {
                type: "success",
                buttons: [
                    {
                        name: _t("Undo"),
                        icon: "undo",
                        onClick: async () => {
                            if (undone) {
                                return;
                            }
                            undone = true;
                            close();
                            await this.orm.call(
                                this.model.resModel,
                                "action_rollback_auto_plan_ids",
                                [result.rollback_map],
                                { context: this.model.meta.context }
                            );
                            await this.model.load();
                        },
                    },
                ],
            }
        );
    }

    async onPrint() {
        const range = this.model.visibleRange;
        if (!range?.start || !range?.end) {
            return;
        }
        const action = await this.orm.call(
            this.model.resModel,
            "action_print_plannings",
            [
                serializeDateTime(range.start),
                serializeDateTime(range.end),
                [],
                this.model.getBaseDomain(),
            ],
            { context: this.model.meta.context }
        );
        if (action) {
            await this.action.doAction(action);
        }
    }

    deleteRecord(record) {
        if (record.rawRecord?.recurrency_id) {
            this.model.unlinkRecord(record.id);
            return;
        }
        super.deleteRecord(record);
    }
}

registry.category("views").add("planning_calendar", {
    ...calendarView,
    Controller: CompleteCalendarController,
    Model: CompleteCalendarModel,
    buttonTemplate: "planning.PlanningCalendarButtons",
});
