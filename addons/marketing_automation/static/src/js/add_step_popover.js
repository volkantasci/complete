// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { Component, onMounted, onWillUnmount, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

export class AddStepMenu extends Component {
    static template = "marketing_automation.AddStepMenu";

    props = useProps({
        left: t.number(),
        top: t.number(),
        canCreateServerAction: t.boolean().optional(false),
        onSelect: t.function(),
        onClose: t.function(),
    });

    setup() {
        this._handleOutsideClick = (ev) => {
            if (!ev.target.closest(".o_mkauto_add_step_menu") && !ev.target.closest(".o_mkauto_edge_btn")) {
                this.props.onClose();
            }
        };
        this._handleKeyDown = (ev) => {
            if (ev.key === "Escape") {
                this.props.onClose();
            }
        };
        onMounted(() => {
            document.addEventListener("pointerdown", this._handleOutsideClick, true);
            document.addEventListener("keydown", this._handleKeyDown);
        });
        onWillUnmount(() => {
            document.removeEventListener("pointerdown", this._handleOutsideClick, true);
            document.removeEventListener("keydown", this._handleKeyDown);
        });
    }

    get sections() {
        const actionItems = [
            {
                key: "subscribe_to_list",
                label: _t("Update Subscription"),
                icon: "contact_mail",
                category: "cat_action",
            },
        ];
        if (this.props.canCreateServerAction) {
            actionItems.push(
                {
                    key: "next_activity",
                    label: _t("Create an Activity"),
                    icon: "verified",
                    category: "cat_action",
                },
                {
                    key: "object_write",
                    label: _t("Update Record"),
                    icon: "edit",
                    category: "cat_action",
                },
                {
                    key: "action",
                    label: _t("Server Action"),
                    icon: "settings",
                    category: "cat_action",
                }
            );
        }
        return [
            {
                title: _t("Communicate"),
                items: [
                    {
                        key: "mail",
                        label: _t("Send Email"),
                        icon: "mail",
                        category: "cat_communicate",
                    },
                    {
                        key: "log_note",
                        label: _t("Log Note"),
                        icon: "edit_square",
                        category: "cat_communicate",
                    },
                ],
            },
            {
                title: _t("Flow Rules"),
                items: [
                    {
                        key: "delay",
                        label: _t("Delay"),
                        icon: "hourglass_empty",
                        category: "cat_flow",
                    },
                    {
                        key: "new_path",
                        label: _t("New Path"),
                        icon: "fork_right",
                        category: "cat_flow",
                        rotate: true,
                    },
                    {
                        key: "split",
                        label: _t("If/Else Split"),
                        icon: "signpost",
                        category: "cat_flow",
                    },
                    {
                        key: "trigger",
                        label: _t("Condition Delay"),
                        icon: "pause_circle",
                        category: "cat_flow",
                    },
                ],
            },
            {
                title: _t("Actions"),
                items: actionItems,
            },
        ];
    }

    get menuStyle() {
        const maxLeft = Math.max(12, window.innerWidth - 246);
        const maxTop = Math.max(12, window.innerHeight - 390);
        const clampedLeft = Math.min(Math.max(12, this.props.left), maxLeft);
        const clampedTop = Math.min(Math.max(12, this.props.top), maxTop);
        return `left: ${clampedLeft}px; top: ${clampedTop}px;`;
    }
}
