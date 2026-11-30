// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { PivotController } from "@web/views/pivot/pivot_controller";
import { pivotView } from "@web/views/pivot/pivot_view";

export class TimesheetValidationPivotController extends PivotController {
    static template = "timesheet_grid.TimesheetValidationPivotView";

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.actionService = useService("action");
    }

    async onValidatePivot() {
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
        await this.model.load(this.model.searchParams);
    }
}

registry.category("views").add("timesheet_validation_pivot_view", {
    ...pivotView,
    Controller: TimesheetValidationPivotController,
});
