// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { ViewButton } from "@web/views/view_button/view_button";
import { evaluateExpr } from "@web/core/py_js/py";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import {
    ProjectProjectListRenderer as ProjectListRendererBase,
} from "@project/views/project_project_list/project_project_list_renderer";
import {
    projectProjectListView as baseProjectListView,
} from "@project/views/project_project_list/project_project_list_view";

export class DatabasesViewButton extends ViewButton {
    setup() {
        super.setup();
        this.action = useService("action");
    }

    onClick(ev, newWindow) {
        const clickParams = this.clickParams;
        if (
            clickParams.type === "object" &&
            clickParams.name === "action_open_self" &&
            this.props.record
        ) {
            // Stop ordinary anchor navigation before the form action is opened.
            ev.preventDefault();
            const record = this.props.record;
            const rootRecords = record.model?.root?.records || [];
            const resIds = rootRecords.length
                ? rootRecords.map((rowRecord) => rowRecord.resId)
                : [record.resId];
            let buttonContext = {};
            if (clickParams.context) {
                buttonContext =
                    typeof clickParams.context === "string"
                        ? evaluateExpr(clickParams.context, record.evalContext)
                        : clickParams.context;
            }
            const context = {
                ...(record.context || {}),
                ...buttonContext,
                active_model: record.resModel,
                active_id: record.resId,
                active_ids: [record.resId],
            };
            this.action.doAction(
                {
                    type: "ir.actions.act_window",
                    res_model: record.resModel,
                    res_id: record.resId,
                    views: [[false, "form"]],
                    view_mode: "form",
                    target: "current",
                    context,
                },
                {
                    newWindow,
                    props: {
                        resId: record.resId,
                        resIds,
                    },
                }
            );
            return;
        }
        return super.onClick(ev, newWindow);
    }
}

export class DatabasesProjectListRenderer extends ProjectListRendererBase {
    static template = "databases.DatabasesProjectListRenderer";
    static components = {
        ...ProjectListRendererBase.components,
        ViewButton: DatabasesViewButton,
    };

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
