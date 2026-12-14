// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import * as projectTaskKanbanNamespace from "@project/views/project_task_kanban/project_task_kanban_view";

/**
 * Enterprise task kanban: aliases the shipped project kanban view under the
 * enterprise registry key so actions and downstream modules can reference it
 * without coupling to the Community key.
 */
const baseKanbanView =
    projectTaskKanbanNamespace.projectTaskKanbanView ||
    projectTaskKanbanNamespace.default;

export const projectEnterpriseTaskKanbanView = { ...baseKanbanView };

registry.category("views").add(
    "project_enterprise_task_kanban",
    projectEnterpriseTaskKanbanView
);