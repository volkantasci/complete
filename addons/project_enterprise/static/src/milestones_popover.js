// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, t, useProps, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

/**
 * Milestone & deadline legend popover of the enterprise timelines. Lists the
 * project spans and milestone deadlines served by ``project.task``'s
 * read-only ``get_all_deadlines`` RPC, flagging reached and exceeded items.
 */
export class MilestonesPopover
    extends Component {
    static template =
        "project_enterprise.MilestonesPopover";
    props = useProps({
        close: t.function().optional(),
        resModel: t.string().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.state = useState({ data: null, loading: true });
        onWillStart(async () => {
            try {
                this.state.data = await this.orm.call(
                    this.props.resModel || "project.task",
                    "get_all_deadlines",
                    []
                );
            } finally {
                this.state.loading = false;
            }
        });
    }

    get milestones() {
        return this.state.data?.milestones || [];
    }

    get projects() {
        return this.state.data?.projects || [];
    }

    onCloseClick() {
        this.props.close?.();
    }
}