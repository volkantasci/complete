// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { Component, onWillStart, signal } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { ListController } from "@web/views/list/list_controller";
import { SelectCreateDialog } from "@web/views/view_dialogs/select_create_dialog";

const EXCLUDED_MODELS = new Set([
    "marketing.campaign",
    "marketing.activity",
    "marketing.participant",
    "marketing.trace",
    "mail.blacklist",
]);

// ---------------------------------------------------------------------------
// 1. Client Action: marketing_automation.save_and_back
// ---------------------------------------------------------------------------

registry.category("actions").add("marketing_automation.save_and_back", async (env) => {
    const actionService = env.services.action;
    if (actionService && typeof actionService.restore === "function") {
        try {
            await actionService.restore();
            return;
        } catch {
            // Fall through to history back
        }
    }
    window.history.back();
});

// ---------------------------------------------------------------------------
// Shared Campaign Picker Helper
// ---------------------------------------------------------------------------

function openSelectCampaignDialog({ dialog, orm, notification, resModel, resIds }) {
    dialog.add(SelectCreateDialog, {
        title: _t("Select a campaign"),
        resModel: "marketing.campaign",
        multiSelect: false,
        noCreate: true,
        domain: [["model_name", "=", resModel]],
        dynamicFilters: [
            {
                description: _t("Running Campaigns"),
                domain: [["state", "=", "running"]],
            },
        ],
        onSelected: async (selectedIds) => {
            if (!selectedIds || !selectedIds.length) {
                return;
            }
            const campId = selectedIds[0];
            try {
                const res = await orm.call(
                    "marketing.campaign",
                    "action_add_participants_manually",
                    [[campId], resModel, resIds]
                );
                const count = res?.enrolled_count ?? 0;
                const campName = res?.campaign_name || _t("campaign");
                notification.add(
                    count === 1
                        ? _t("1 participant enrolled in %(name)s.", { name: campName })
                        : _t("%(count)s participants enrolled in %(name)s.", {
                              count,
                              name: campName,
                          }),
                    { type: "success" }
                );
            } catch (err) {
                notification.add(
                    err?.data?.message || err?.message || _t("Could not enroll participants."),
                    { type: "danger" }
                );
            }
        },
    });
}

// ---------------------------------------------------------------------------
// 2. Global ListController Patch: Actions -> Send to Campaign (sequence 15)
// ---------------------------------------------------------------------------

patch(ListController.prototype, {
    setup() {
        super.setup(...arguments);
        this._mkautoEnabled = signal(false);
        this._mkautoNotification = useService("notification");
        onWillStart(async () => {
            if (!EXCLUDED_MODELS.has(this.props.resModel)) {
                try {
                    this._mkautoEnabled.set(
                        await user.hasGroup("marketing_automation.group_marketing_automation_user")
                    );
                } catch {
                    this._mkautoEnabled.set(false);
                }
            }
        });
    },

    getStaticActionMenuItems() {
        const items = super.getStaticActionMenuItems(...arguments);
        items["add-participants"] = {
            isAvailable: () =>
                Boolean(this._mkautoEnabled?.()) && !EXCLUDED_MODELS.has(this.props.resModel),
            sequence: 15,
            icon: "send",
            description: _t("Send to Campaign"),
            callback: async () => {
                const resIds = await this.model.root.getResIds(true);
                if (!resIds.length) {
                    return;
                }
                openSelectCampaignDialog({
                    dialog: this.dialogService,
                    orm: this.orm,
                    notification: this._mkautoNotification,
                    resModel: this.props.resModel,
                    resIds,
                });
            },
        };
        return items;
    },
});

// ---------------------------------------------------------------------------
// 3. Global Form Cog Menu Submenu: Marketing -> Add to Campaign / See Participants
// ---------------------------------------------------------------------------

export class MarketingCogMenu extends Component {
    static template = "marketing_automation.MarketingCogMenu";
    static components = { Dropdown, DropdownItem };

    setup() {
        this.dialogService = useService("dialog");
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.actionService = useService("action");
    }

    get resModel() {
        return this.env.searchModel?.resModel || this.env.model?.config?.resModel;
    }

    get resId() {
        return this.env.model?.root?.resId || false;
    }

    onAddToCampaign() {
        if (!this.resModel || !this.resId) {
            return;
        }
        openSelectCampaignDialog({
            dialog: this.dialogService,
            orm: this.orm,
            notification: this.notification,
            resModel: this.resModel,
            resIds: [this.resId],
        });
    }

    async onSeeParticipants() {
        if (!this.resModel || !this.resId) {
            return;
        }
        await this.actionService.doAction({
            type: "ir.actions.act_window",
            name: _t("Participants"),
            res_model: "marketing.participant",
            view_mode: "list,form",
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain: [
                ["model_name", "=", this.resModel],
                ["res_id", "=", this.resId],
            ],
            context: { create: false },
        });
    }
}

registry.category("cogMenu").add(
    "marketing_automation-cog-menu",
    {
        Component: MarketingCogMenu,
        groupNumber: 30,
        isDisplayed: async (env) => {
            if (env.config?.viewType !== "form") {
                return false;
            }
            const resModel = env.searchModel?.resModel || env.model?.config?.resModel;
            const resId = env.model?.root?.resId;
            if (!resModel || !resId || EXCLUDED_MODELS.has(resModel)) {
                return false;
            }
            return user.hasGroup("marketing_automation.group_marketing_automation_user");
        },
    },
    { sequence: 30 }
);
