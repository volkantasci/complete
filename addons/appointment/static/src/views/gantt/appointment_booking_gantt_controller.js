// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { onWillStart, signal } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { usePopover } from "@web/core/popover/popover_hook";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { TimelineController } from "@web_gantt/timeline_controller";
import { POPOVER_CLOSE_LOCK, TimelineRenderer } from "@web_gantt/timeline_renderer";
import { AppointmentBookingGanttPopover } from "./appointment_booking_gantt_popover";

export class AppointmentBookingGanttController extends TimelineController {
    static template = "appointment.AppointmentBookingGanttController";

    setup() {
        super.setup();
        this.actionService = useService("action");
        this.isAppointmentManager = signal(false);
        onWillStart(async () => {
            const isMgr = await user.hasGroup("appointment.group_appointment_manager");
            this.isAppointmentManager.set(Boolean(isMgr));
        });
    }

    async onAddClosingDay() {
        await this.actionService.doAction(
            {
                type: "ir.actions.act_window",
                name: _t("Add Closing Day"),
                res_model: "appointment.leave",
                views: [[false, "form"]],
                target: "new",
            },
            {
                onClose: () => {
                    if (!this.model.disposed) {
                        this.model.reload();
                    }
                },
            }
        );
    }
}

export class AppointmentBookingGanttRenderer extends TimelineRenderer {
    setup() {
        super.setup();
        this.popover = usePopover(AppointmentBookingGanttPopover, {
            position: "bottom",
            closeOnClickAway: (target) => !this._isPopoverAnchor(target),
            onClose: () => {
                if (this._popoverFor !== null) {
                    this._lockClicks(POPOVER_CLOSE_LOCK, false);
                }
                this._popoverFor = null;
            },
        });
    }

    get layout() {
        const res = super.layout;
        if (res?.rows) {
            for (const row of res.rows) {
                if (row?.row && (row.row.value === false || String(row.row.name || "").startsWith("Undefined "))) {
                    row.row.name = _t("Unassigned");
                }
            }
        }
        return res;
    }

    pillClass(pill, row) {
        const base = super.pillClass(pill, row);
        const status = pill.record?.raw?.appointment_status;
        if (!status) {
            return base;
        }
        return `${base} o_appointment_gantt_pill o_appointment_pill_${status}`;
    }
}
