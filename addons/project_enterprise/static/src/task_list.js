// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { SearchModel } from "@web/search/search_model";
import { listView } from "@web/views/list/list_view";
import { HighlightProjectTaskSearchModelBase } from "./highlight_project_task_search_model";

/** List search model aware of the enterprise conflict drilldown. */
export class ProjectEnterpriseListSearchModel extends SearchModel {}
for (const member of ["_peContext", "conflictHighlightActive"]) {
    Object.defineProperty(
        ProjectEnterpriseListSearchModel.prototype,
        member,
        Object.getOwnPropertyDescriptor(HighlightProjectTaskSearchModelBase.prototype, member)
    );
}
ProjectEnterpriseListSearchModel.prototype.ensureConflictHighlights =
    HighlightProjectTaskSearchModelBase.prototype.ensureConflictHighlights;

/**
 * Enterprise task list: keeps the Community list machinery and adds the
 * conflict-highlight awareness shared with the Task Gantt.
 */
export const projectEnterpriseTaskListView = {
    ...listView,
    SearchModel: ProjectEnterpriseListSearchModel,
};

registry.category("views").add(
    "project_enterprise_task_list",
    projectEnterpriseTaskListView
);