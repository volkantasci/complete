// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { kanbanView } from "@web/views/kanban/kanban_view";
import {
    AppointmentTypeKanbanController,
    AppointmentTypeKanbanRenderer,
} from "./appointment_type_kanban_controller";

export const appointmentTypeKanbanView = {
    ...kanbanView,
    Controller: AppointmentTypeKanbanController,
    Renderer: AppointmentTypeKanbanRenderer,
};

registry.category("views").add("appointment_type_kanban", appointmentTypeKanbanView);
