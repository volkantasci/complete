// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import {
    RottingStatusBarDurationField,
    rottingStatusBarDurationField,
} from "@mail/js/rotting_mixin/rotting_statusbar";
import { formatDuration } from "@web/core/l10n/dates";
import { registry } from "@web/core/registry";

export class HelpdeskRottingStatusBarDurationField extends RottingStatusBarDurationField {
    getAllItems() {
        const items = super.getAllItems();
        const workingTracking = this.props.record.data.duration_stage_tracking;
        if (workingTracking && Object.keys(workingTracking).length) {
            for (const item of items) {
                const minutes = workingTracking[String(item.value)] || 0;
                if (minutes > 0) {
                    item.shortTimeInStage = formatDuration(minutes * 60, false);
                    item.fullTimeInStage = formatDuration(minutes * 60, true);
                } else {
                    delete item.shortTimeInStage;
                    delete item.fullTimeInStage;
                }
            }
        }
        return items;
    }
}

export const helpdeskRottingStatusBarDurationField = {
    ...rottingStatusBarDurationField,
    component: HelpdeskRottingStatusBarDurationField,
    fieldDependencies: [
        ...(rottingStatusBarDurationField.fieldDependencies || []),
        { name: "duration_stage_tracking", type: "JSON" },
    ],
};

registry
    .category("fields")
    .add("helpdesk_rotting_statusbar_duration", helpdeskRottingStatusBarDurationField);
