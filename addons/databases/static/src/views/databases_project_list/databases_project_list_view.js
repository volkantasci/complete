// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import {
    ProjectProjectListRenderer as ProjectListRendererBase,
} from "@project/views/project_project_list/project_project_list_renderer";
import {
    projectProjectListView as baseProjectListView,
} from "@project/views/project_project_list/project_project_list_view";

export class DatabasesProjectListRenderer extends ProjectListRendererBase {
    static template = "databases.DatabasesProjectListRenderer";

    getRowClass(record) {
        const classes = super.getRowClass(record);
        return classes ? `${classes} o_databases_row` : "o_databases_row";
    }

    onCellClicked(record, column, ev, isMiddleClick) {
        if (column && column.type === "button_group") {
            return;
        }
        return super.onCellClicked(record, column, ev, isMiddleClick);
    }
}

export const databasesProjectListView = { ...baseProjectListView };
databasesProjectListView.Renderer = DatabasesProjectListRenderer;

registry.category('views').add('databases_project_list', databasesProjectListView);
