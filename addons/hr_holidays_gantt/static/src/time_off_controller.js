// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { onWillStart } from "@odoo/owl";
import { userHasEmployeeInCurrentCompany } from "@hr_holidays/utils";
import { TimeOffFormViewDialog } from "@hr_holidays/views/view_dialog/form_view_dialog";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { TimelineController } from "@web_gantt/timeline_controller";

/**
 * R6: the controller of both time-off views. The base TimelineController's New button is kept
 * (the report view has create="0" so the framework hides it); clicking it runs the create flow:
 * a user without an employee in the current company gets the UserError alert, otherwise the
 * Community dashboard New Time Off form opens in a medium dialog. Only the create dialog gets
 * the reload/delete/cancel callbacks; the multi-selection part is deferred with 002e3.
 */
export class TimeOffController extends TimelineController {
    setup() {
        super.setup();
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.hasEmployee = false;
        onWillStart(async () => {
            this.hasEmployee = await userHasEmployeeInCurrentCompany(this.orm);
        });
    }

    async _createForNew() {
        const ctx = this.props.context || {};
        const employeeId =
            ctx.active_model === "hr.employee" && ctx.active_id
                ? ctx.active_id
                : ctx.default_employee_id;
        if (!employeeId && !this.hasEmployee) {
            this.dialog.add(AlertDialog, {
                title: _t("UserError"),
                body: _t(
                    "This operation is not allowed as you are not linked to an employee in the current company."
                ),
            });
            return;
        }
        const context = { ...ctx };
        if (employeeId) {
            context.default_employee_id = employeeId;
        }
        this.dialog.add(TimeOffFormViewDialog, {
            resModel: "hr.leave",
            title: _t("New Time Off"),
            viewId: this.props.archInfo.formViewId,
            size: "md",
            context,
            onRecordSaved: () => {
                this.model.load();
            },
            // deleting the new record does nothing to the Gantt; cancelling a request reloads it
            onRecordDeleted: () => {},
            onLeaveCancelled: () => {
                this.model.load();
            },
        });
    }
}
