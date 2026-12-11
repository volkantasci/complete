// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import {
    ProgressBarField,
    progressBarField,
} from "@web/views/fields/progress_bar/progress_bar_field";

function ensureActionHasViews(payload, fallbackMode = "list") {
    if (payload && payload.type === "ir.actions.act_window" && !payload.views) {
        return { ...payload, views: [[false, fallbackMode]] };
    }
    return payload;
}

const GOAL_BAR_TPL = "hr_appraisal_skills.GoalProgressBarField";

export class CompleteGoalProgressBar extends ProgressBarField {
    static template = GOAL_BAR_TPL;

    setup() {
        super.setup();
        this.ormService = useService("orm");
        this.actionService = useService("action");
    }

    get isClickableGoalBar() {
        return Boolean(this.props.record && this.props.record.resId);
    }

    async onOpenLinkedGoals(ev) {
        if (!this.isClickableGoalBar) {
            return;
        }
        ev.stopPropagation();
        ev.preventDefault();
        const targetAction = await this.ormService.call(
            this.props.record.resModel,
            "action_open_current_goals",
            [[this.props.record.resId]]
        );
        if (targetAction) {
            await this.actionService.doAction(ensureActionHasViews(targetAction));
        }
    }
}

export const completeGoalProgressBarWidget = {
    ...progressBarField,
    component: CompleteGoalProgressBar,
};

const fieldsCategory = registry.category("fields");
fieldsCategory.add("goal_progressbar", completeGoalProgressBarWidget);
