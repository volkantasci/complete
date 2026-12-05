// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component } from "@odoo/owl";
import { useCommand } from "@web/core/commands/command_hook";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class VoipSystrayItem extends Component {
    static template = "voip.VoipSystrayItem";

    setup() {
        this.voip = useService("voip");
        this.ui = useService("ui");
        useCommand(_t("Toggle Softphone"), () => this.onClickToggle(), {
            category: "apps",
            hotkey: "shift+s",
            global: true,
        });
    }

    get isVisible() {
        if (this.ui.isSmall && !this.voip.canPlaceCalls() && !this.voip.hasLiveSession()) {
            return false;
        }
        return true;
    }

    get frontSession() {
        return this.voip.getFrontSession();
    }

    get statusPill() {
        const sess = this.frontSession;
        if (sess) {
            if (sess.status === "incoming") {
                return {
                    label: _t("Incoming call…"),
                    cls: "o_voip_systray_pill_live o_voip_ringing",
                    icon: "phone_in_talk",
                };
            }
            if (sess.isHeld) {
                return {
                    label: _t("On hold"),
                    cls: "o_voip_systray_pill_hold",
                    icon: "pause",
                };
            }
            if (this.voip.state.config.mode === "demo") {
                return {
                    label: _t("Demo call"),
                    cls: "o_voip_systray_pill_live",
                    icon: "phone_in_talk",
                };
            }
            return {
                label: sess.status === "calling" ? _t("Calling…") : _t("In call"),
                cls: "o_voip_systray_pill_live",
                icon: "phone_in_talk",
            };
        }
        if (this.voip.state.uploadingRecordings > 0) {
            return {
                label: _t("Processing…"),
                cls: "o_voip_systray_pill_hold",
                icon: "cloud_upload",
            };
        }
        return null;
    }

    get missedCalls() {
        return this.voip.state.config.missedCalls || 0;
    }

    get isDnd() {
        return this.voip.isDndActive();
    }

    async onClickToggle() {
        await this.voip.toggleSoftphone();
    }
}

registry.category("systray").add(
    "voip",
    {
        Component: VoipSystrayItem,
    },
    { sequence: 26 }
);
