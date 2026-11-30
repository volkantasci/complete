// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import {
    dashboardActionRegistry as viewerSidebarActions,
} from "@spreadsheet_dashboard/bundle/dashboard_action/dashboard_action";
import {
    DashboardLoader as ViewerDashboardLoader,
} from "@spreadsheet_dashboard/bundle/dashboard_action/dashboard_loader_service";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { patch } from "@web/core/utils/patch";

patch(ViewerDashboardLoader.prototype, {
    _getFetchGroupsSpecification() {
        const spec = super._getFetchGroupsSpecification(...arguments);
        const childFields = spec.published_dashboard_ids && spec.published_dashboard_ids.fields;
        if (childFields) {
            childFields.is_from_data = {};
        }
        return spec;
    },
});

export class SidebarEditActionButton extends Component {
    static template = "spreadsheet_dashboard_edition.DashboardEditButton";

    props = useProps({
        dashboardId: t.number(),
        onClick: t.function(),
        data: t.object().optional(),
    });

    setup() {
        this.accessState = proxy({ canManage: false });
        onWillStart(async () => {
            this.accessState.canManage = await user.hasGroup(
                "spreadsheet_dashboard.group_dashboard_manager"
            );
        });
    }

    get showButton() {
        return Boolean(this.accessState.canManage && window.odoo && window.odoo.debug);
    }

    get fromStandardXml() {
        return Boolean(this.props.data && this.props.data.is_from_data);
    }

    get hintText() {
        if (this.fromStandardXml) {
            return _t(
                "Built-in dashboard: direct modifications may be overwritten on future upgrades. Consider duplicating it first."
            );
        }
        return _t("Edit");
    }

    triggerEdit(ev) {
        ev.stopPropagation();
        this.props.onClick(this.props.dashboardId);
    }
}

viewerSidebarActions.add("dashboard_edit", SidebarEditActionButton);
