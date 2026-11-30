// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";

import { IconDesigner } from "@web_studio/app_creator/icon_designer";
import { APP_CREATOR_FEATURES } from "@web_studio/client_action/studio_icons";

export class AppCreator extends Component {
    static template = "web_studio.AppCreator";
    static components = { IconDesigner };

    setup() {
        this.studio = useService("studio");
        this.menu = useService("menu");
        this.orm = useService("orm");
        this.notification = useService("notification");

        const defaultOptions = {};
        for (const f of APP_CREATOR_FEATURES) {
            defaultOptions[f.key] = Boolean(f.defaultOn);
        }

        this.state = proxy({
            step: 1,
            appName: "",
            menuName: "",
            modelChoice: "new",
            existingModelId: "",
            availableModels: [],
            isMultiCompany: false,
            iconGlyph: "home",
            iconColor: "#00CEB3",
            backgroundColor: "#FFFFFF",
            uploadedDataUrl: null,
            options: defaultOptions,
            submitting: false,
        });

        onWillStart(async () => {
            const multiComp = await user.hasGroup("base.group_multi_company");
            this.state.isMultiCompany = Boolean(multiComp);
            const modelsList = await this.orm.searchRead(
                "ir.model",
                [["transient", "=", false]],
                ["id", "name", "model"],
                { order: "name asc" }
            );
            this.state.availableModels = modelsList || [];
        });
    }

    get visibleFeatures() {
        return APP_CREATOR_FEATURES.filter(
            (f) => !f.multiCompanyOnly || this.state.isMultiCompany
        );
    }

    get canAdvanceStep2() {
        return Boolean((this.state.appName || "").trim());
    }

    get canAdvanceStep3() {
        if (!(this.state.menuName || "").trim()) {
            return false;
        }
        if (this.state.modelChoice === "existing") {
            return Boolean(this.state.existingModelId);
        }
        return true;
    }

    onAppNameInput(ev) {
        this.state.appName = ev.target.value;
    }

    onMenuNameInput(ev) {
        this.state.menuName = ev.target.value;
    }

    setModelChoice(choice) {
        this.state.modelChoice = choice;
    }

    onExistingModelChange(ev) {
        this.state.existingModelId = ev.target.value;
    }

    onIconChanged(patch) {
        Object.assign(this.state, patch);
    }

    toggleFeature(key) {
        this.state.options[key] = !this.state.options[key];
    }

    prevStep() {
        if (this.state.step > 1) {
            this.state.step -= 1;
        }
    }

    async nextStep() {
        if (this.state.step === 1) {
            this.state.step = 2;
        } else if (this.state.step === 2 && this.canAdvanceStep2) {
            if (!this.state.menuName) {
                this.state.menuName = this.state.appName;
            }
            this.state.step = 3;
        } else if (this.state.step === 3 && this.canAdvanceStep3) {
            if (this.state.modelChoice === "existing") {
                await this.submitApp();
            } else {
                this.state.step = 4;
            }
        }
    }

    async onKeyDown(ev) {
        if (ev.key === "Enter" && !ev.shiftKey) {
            ev.preventDefault();
            if (this.state.step === 4) {
                await this.submitApp();
            } else {
                await this.nextStep();
            }
        }
    }

    async submitApp() {
        if (this.state.submitting) {
            return;
        }
        this.state.submitting = true;
        try {
            let iconPayload;
            if (this.state.uploadedDataUrl && this.state.uploadedDataUrl.startsWith("data:")) {
                iconPayload = { web_icon_data: this.state.uploadedDataUrl.split(",", 2)[1] };
            } else {
                iconPayload = [
                    this.state.iconGlyph,
                    this.state.iconColor,
                    this.state.backgroundColor,
                ];
            }
            const res = await rpc("/web_studio/create_new_app", {
                app_name: this.state.appName.trim(),
                menu_name: (this.state.menuName || this.state.appName).trim(),
                model_choice: this.state.modelChoice,
                model_id: this.state.modelChoice === "existing" ? Number(this.state.existingModelId) : false,
                model_options: { ...this.state.options },
                icon: iconPayload,
            });
            await this.menu.reload();
            if (res && res.menu_id) {
                const appMenu = this.menu.getMenu(res.menu_id);
                if (appMenu) {
                    this.menu.setCurrentMenu(appMenu);
                }
            }
            if (res && res.action_id) {
                await this.studio.open("editor", res.action_id, { viewType: "form" });
            }
        } catch (err) {
            this.notification.add(
                (err && err.data && err.data.message) || err.message || "Could not create app.",
                { type: "danger" }
            );
        } finally {
            this.state.submitting = false;
        }
    }
}
