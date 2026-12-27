// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { Component, onWillStart, signal } from "@odoo/owl";
import { employeeTimelineView } from "@hr_gantt/employee_timeline_view";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";

async function checkCampaignEligibility(orm, context) {
    if (context?.hide_campaign_button) {
        return false;
    }
    if (await user.hasGroup("hr_appraisal.group_hr_appraisal_user")) {
        return true;
    }
    try {
        return Boolean(await orm.call("hr.appraisal", "_can_launch_appraisal_campaign", []));
    } catch {
        return false;
    }
}

export class AppraisalKanbanController extends KanbanController {
    setup() {
        super.setup();
        this.orm = useService("orm");
        this.campaignEligible = signal(false);
        onWillStart(async () => {
            this.campaignEligible.set(
                await checkCampaignEligibility(this.orm, this.props.context)
            );
        });
    }

    get canLaunchCampaign() {
        return this.campaignEligible();
    }

    async onClickLaunchCampaign() {
        const action = await this.orm.call(
            "hr.appraisal",
            "action_open_appraisal_campaign_wizard",
            [],
            { context: this.props.context }
        );
        if (action) {
            await this.actionService.doAction(action);
        }
    }
}

registry.category("views").add("appraisal_kanban_view", {
    ...kanbanView,
    Controller: AppraisalKanbanController,
    buttonTemplate: "hr_appraisal.AppraisalKanbanButtons",
});

export class AppraisalListController extends ListController {
    setup() {
        super.setup();
        this.orm = useService("orm");
        this.campaignEligible = signal(false);
        onWillStart(async () => {
            this.campaignEligible.set(
                await checkCampaignEligibility(this.orm, this.props.context)
            );
        });
    }

    get canLaunchCampaign() {
        return this.campaignEligible();
    }

    async onClickLaunchCampaign() {
        const action = await this.orm.call(
            "hr.appraisal",
            "action_open_appraisal_campaign_wizard",
            [],
            { context: this.props.context }
        );
        if (action) {
            await this.actionService.doAction(action);
        }
    }
}

registry.category("views").add("appraisal_list_view", {
    ...listView,
    Controller: AppraisalListController,
    buttonTemplate: "hr_appraisal.AppraisalListButtons",
});

registry.category("views").add("appraisal_gantt", {
    ...employeeTimelineView,
});

export class GoalKanbanController extends KanbanController {
    setup() {
        super.setup();
        this.isAppraisalOfficer = signal(false);
        onWillStart(async () => {
            this.isAppraisalOfficer.set(
                await user.hasGroup("hr_appraisal.group_hr_appraisal_user")
            );
        });
    }

    get actionMenuItems() {
        const items = super.actionMenuItems;
        if (this.props.resModel !== "hr.appraisal.goal" || this.isAppraisalOfficer()) {
            return items;
        }
        return {
            ...items,
            action: (items.action || []).filter(
                (item) => item.description !== _t("Save as template")
            ),
        };
    }

    async onClickOpenLibrary() {
        await this.actionService.doAction("hr_appraisal.action_hr_appraisal_goal_library_modal");
    }
}

registry.category("views").add("goal_kanban_view", {
    ...kanbanView,
    Controller: GoalKanbanController,
    buttonTemplate: "hr_appraisal.GoalKanbanButtons",
});

export class GoalListController extends ListController {
    setup() {
        super.setup();
        this.isAppraisalOfficer = signal(false);
        onWillStart(async () => {
            this.isAppraisalOfficer.set(
                await user.hasGroup("hr_appraisal.group_hr_appraisal_user")
            );
        });
    }

    get actionMenuItems() {
        const items = super.actionMenuItems;
        if (this.props.resModel !== "hr.appraisal.goal" || this.isAppraisalOfficer()) {
            return items;
        }
        return {
            ...items,
            action: (items.action || []).filter(
                (item) => item.description !== _t("Save as template")
            ),
        };
    }

    async onClickOpenLibrary() {
        await this.actionService.doAction("hr_appraisal.action_hr_appraisal_goal_library_modal");
    }
}

registry.category("views").add("goal_list_view", {
    ...listView,
    Controller: GoalListController,
    buttonTemplate: "hr_appraisal.GoalListButtons",
});

export class GoalDeleteFormController extends FormController {
    async deleteRecord() {
        const rec = this.model.root;
        const hasChildren = (rec.data.child_count || 0) > 0;
        if (!hasChildren) {
            return super.deleteRecord();
        }
        this.dialogService.add(ConfirmationDialog, {
            title: _t("Delete Goal and Sub-goals"),
            body: _t("This goal contains sub-goals. Delete the goal together with all descendant sub-goals?"),
            confirmLabel: _t("Delete with children"),
            cancelLabel: _t("Cancel"),
            confirm: async () => {
                await this.orm.call("hr.appraisal.goal", "recursive_unlink", [[rec.resId]]);
                this.env.config.historyBack();
            },
        });
    }
}

registry.category("views").add("appraisal_goal_delete_form", {
    ...formView,
    Controller: GoalDeleteFormController,
});

export class GoalDeleteListController extends ListController {
    async onDeleteSelectedRecords() {
        const ids = await this.model.root.getResIds(true);
        if (!ids.length) {
            return super.onDeleteSelectedRecords();
        }
        const children = await this.orm.searchCount("hr.appraisal.goal", [
            ["parent_id", "in", ids],
        ]);
        if (!children) {
            return super.onDeleteSelectedRecords();
        }
        this.dialogService.add(ConfirmationDialog, {
            title: _t("Delete Goals with Sub-goals"),
            body: _t("At least one selected goal has sub-goals. Delete all selected goals along with their sub-goals?"),
            confirmLabel: _t("Delete with children"),
            cancelLabel: _t("Cancel"),
            confirm: async () => {
                await this.orm.call("hr.appraisal.goal", "recursive_unlink", [ids]);
                await this.model.root.load();
            },
        });
    }
}

registry.category("views").add("appraisal_goal_delete_list", {
    ...listView,
    Controller: GoalDeleteListController,
});

export class GoalLibraryListController extends ListController {
    async openRecord(record) {
        const action = await this.orm.call(
            "hr.appraisal.goal",
            "action_select_employees",
            [[record.resId]]
        );
        if (action) {
            await this.actionService.doAction(action);
        }
    }
}

registry.category("views").add("goal_library_list", {
    ...listView,
    Controller: GoalLibraryListController,
});

export class EmployeeSelectionListController extends ListController {
    setup() {
        super.setup();
        this.notification = useService("notification");
    }

    async onConfirmEmployees() {
        const empIds = await this.model.root.getResIds(true);
        const tplIds = this.props.context?.goal_template_ids || [];
        if (!empIds.length) {
            this.notification.add(_t("Select at least one employee first."), { type: "warning" });
            return;
        }
        const created = await this.orm.call("hr.appraisal.goal", "generate_goals", [
            tplIds,
            empIds,
        ]);
        this.notification.add(
            _t("Generated %s goal(s) from the selected template.", (created || []).length),
            { type: "success" }
        );
        await this.actionService.doAction({ type: "ir.actions.act_window_close" });
    }
}

registry.category("views").add("hr_employee_selection_list", {
    ...listView,
    Controller: EmployeeSelectionListController,
    buttonTemplate: "hr_appraisal.EmployeeSelectionButtons",
});

export class AppraisalPrintMenuItem extends Component {
    static template = "hr_appraisal.PrintCogMenuItem";
    static components = { DropdownItem };

    onPrint() {
        window.print();
    }
}

registry.category("cogMenu").add(
    "print-action-menu",
    {
        Component: AppraisalPrintMenuItem,
        groupNumber: 15,
        isDisplayed: ({ config, searchModel }) =>
            config.viewType === "form" && searchModel.resModel === "hr.appraisal",
    },
    { sequence: 20 }
);
