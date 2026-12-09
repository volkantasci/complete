// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class DmMergeDetailsDialog extends Component {
    static template = "data_cleaning.DmMergeDetailsDialog";
    static components = { Dialog };

    props = useProps({
        groupId: t.number(),
        recordId: t.number(),
        close: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.state = proxy({
            preview: null,
            activeKey: "match",
        });

        onWillStart(async () => {
            this.state.preview = await this.orm.call(
                "data_merge.group",
                "get_merge_preview",
                [[this.props.groupId], this.props.recordId]
            );
        });
    }

    get dialogTitle() {
        return _t("Merge Details");
    }

    initials(label) {
        const parts = String(label || "?")
            .trim()
            .split(/\s+/)
            .slice(0, 2);
        return parts.map((p) => p[0] || "").join("").toUpperCase() || "?";
    }

    toggleSection(sectionKey) {
        this.state.activeKey = this.state.activeKey === sectionKey ? null : sectionKey;
    }

    isOpen(sectionKey) {
        return this.state.activeKey === sectionKey;
    }

    async openRelatedRecords(relation, side) {
        const domain = side === "master" ? relation.master_domain : relation.source_domain;
        this.props.close();
        await this.actionService.doAction({
            type: "ir.actions.act_window",
            name: relation.model_label,
            res_model: relation.model,
            view_mode: "list,form",
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain,
        });
    }
}

function launchMergeDetailsDialog(env, action) {
    const params = action?.params || {};
    const groupId = Number(params.group_id);
    const recordId = Number(params.record_id);
    if (!groupId || !recordId) {
        return;
    }
    env.services.dialog.add(DmMergeDetailsDialog, { groupId, recordId });
}

registry.category("actions").add("data_merge_details_dialog", launchMergeDetailsDialog);
