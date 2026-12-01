// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, t, useProps } from "@odoo/owl";
import { View } from "@web/views/view";

export class GenericViewCanvas extends Component {
    static template = "web_studio.GenericViewCanvas";
    static components = { View };

    props = useProps({
        resModel: t.string(),
        viewType: t.string(),
        viewId: t.any().optional(),
        searchViewId: t.any().optional(),
        revKey: t.number().optional(),
    });

    get viewProps() {
        const vId = this.props.viewId || false;
        const sId = this.props.searchViewId || false;
        return {
            resModel: this.props.resModel,
            type: this.props.viewType,
            viewId: vId,
            searchViewId: sId,
            views: [
                [vId, this.props.viewType],
                [sId, "search"],
            ],
            display: { controlPanel: false },
            noBreadcrumbs: true,
        };
    }
}
