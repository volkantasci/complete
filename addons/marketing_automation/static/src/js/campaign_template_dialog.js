// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

export class CampaignTemplateDialog extends Component {
    static template = "marketing_automation.CampaignTemplateDialog";
    static components = { Dialog };

    props = useProps({
        close: t.function(),
        onTemplateLoaded: t.function().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.state = proxy({
            loading: true,
            submitting: false,
            templates: [],
            selectedKey: "hot_contacts",
        });

        onWillStart(async () => {
            const info = await this.orm.call(
                "marketing.campaign",
                "get_campaign_templates_info",
                []
            );
            const entries = Object.entries(info || {}).map(([key, meta]) => ({
                key,
                title: meta.title,
                description: meta.description,
                category: meta.category,
            }));
            this.state.templates = entries;
            if (entries.length > 0) {
                this.state.selectedKey = entries[0].key;
            }
            this.state.loading = false;
        });
    }

    get dialogTitle() {
        return _t("Create a Marketing Automation Campaign");
    }

    selectTemplate(key) {
        this.state.selectedKey = key;
    }

    async onConfirm() {
        if (!this.state.selectedKey || this.state.submitting) {
            return;
        }
        this.state.submitting = true;
        try {
            const action = await this.orm.call(
                "marketing.campaign",
                "get_action_marketing_campaign_from_template",
                [this.state.selectedKey]
            );
            this.props.close();
            if (this.props.onTemplateLoaded) {
                await this.props.onTemplateLoaded(action);
            } else if (action) {
                await this.actionService.doAction(action, { clearBreadcrumbs: false });
            }
        } finally {
            this.state.submitting = false;
        }
    }
}
