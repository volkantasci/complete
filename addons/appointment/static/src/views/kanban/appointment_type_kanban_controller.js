// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { onWillStart, signal } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { KanbanRenderer } from "@web/views/kanban/kanban_renderer";
import { AppointmentTemplatePickerDialog } from "./appointment_template_picker_dialog";

export class AppointmentTypeKanbanRenderer extends KanbanRenderer {
    static template = "appointment.AppointmentTypeKanbanRenderer";

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.templates = signal([]);
        onWillStart(async () => {
            const items = await this.orm.call(
                "appointment.type",
                "get_appointment_type_templates_data",
                []
            );
            this.templates.set(items || []);
        });
    }

    get showEmptyTemplates() {
        const list = this.props.list;
        return !list.isGrouped && list.records.length === 0 && !this.props.list.model.useSampleModel;
    }

    async onSelectEmptyTemplate(templateKey) {
        const action = await this.orm.call(
            "appointment.type",
            "action_setup_appointment_type_template",
            [templateKey]
        );
        if (action) {
            await this.actionService.doAction(action);
        }
    }
}

export class AppointmentTypeKanbanController extends KanbanController {
    static template = "appointment.AppointmentTypeKanbanController";

    setup() {
        super.setup();
        this.dialogService = useService("dialog");
        this.orm = useService("orm");
        this.actionService = useService("action");
    }

    async createRecord() {
        this.dialogService.add(AppointmentTemplatePickerDialog, {
            onSelectTemplate: async (templateKey) => {
                const action = await this.orm.call(
                    "appointment.type",
                    "action_setup_appointment_type_template",
                    [templateKey]
                );
                if (action) {
                    await this.actionService.doAction(action);
                }
            },
        });
    }

    async onClickShareAll() {
        const recordIds = this.model.root.records.map((r) => r.resId).filter(Boolean);
        const action = await this.orm.call(
            "appointment.type",
            "action_share_invite",
            [recordIds]
        );
        if (action) {
            await this.actionService.doAction(action);
        }
    }
}
