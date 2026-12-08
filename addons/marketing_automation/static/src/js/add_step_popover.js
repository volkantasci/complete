// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import {
    Component,
    onMounted,
    onPatched,
    onWillUnmount,
    proxy,
    signal,
    t,
    useProps,
} from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

const VIEWPORT_MARGIN = 12;
const ANCHOR_GAP = 8;
const DEFAULT_MENU_WIDTH = 232;
const DEFAULT_MENU_HEIGHT = 445;

export class AddStepMenu extends Component {
    static template = "marketing_automation.AddStepMenu";

    menuRef = signal.ref();

    props = useProps({
        left: t.number(),
        top: t.number(),
        anchorTop: t.number().optional(0),
        anchorBottom: t.number().optional(0),
        canCreateServerAction: t.boolean().optional(false),
        onSelect: t.function(),
        onClose: t.function(),
    });

    setup() {
        this.layout = proxy(this._computeCoords(DEFAULT_MENU_WIDTH, DEFAULT_MENU_HEIGHT));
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
        this._handleResize = () => {
            this._reposition();
        };
        onMounted(() => {
            document.addEventListener("pointerdown", this._handleOutsideClick, true);
            document.addEventListener("keydown", this._handleKeyDown);
            window.addEventListener("resize", this._handleResize);
            this._reposition();
        });
        onPatched(() => {
            this._reposition();
        });
        onWillUnmount(() => {
            document.removeEventListener("pointerdown", this._handleOutsideClick, true);
            document.removeEventListener("keydown", this._handleKeyDown);
            window.removeEventListener("resize", this._handleResize);
        });
    }

    _computeCoords(menuWidth, menuHeight) {
        const vw = window.innerWidth;
        const vh = window.innerHeight;
        const maxHeight = Math.max(160, vh - VIEWPORT_MARGIN * 2);
        const effHeight = Math.min(menuHeight, maxHeight);
        const anchorBottom = this.props.anchorBottom || this.props.top - ANCHOR_GAP;
        const anchorTop = this.props.anchorTop || Math.max(0, anchorBottom - 28);
        const spaceBelow = vh - anchorBottom - ANCHOR_GAP - VIEWPORT_MARGIN;
        const spaceAbove = anchorTop - ANCHOR_GAP - VIEWPORT_MARGIN;

        let top;
        if (effHeight <= spaceBelow) {
            top = anchorBottom + ANCHOR_GAP;
        } else if (effHeight <= spaceAbove) {
            top = anchorTop - ANCHOR_GAP - effHeight;
        } else {
            top = Math.max(VIEWPORT_MARGIN, vh - VIEWPORT_MARGIN - effHeight);
        }
        top = Math.round(Math.min(Math.max(VIEWPORT_MARGIN, top), Math.max(VIEWPORT_MARGIN, vh - VIEWPORT_MARGIN - effHeight)));
        const maxLeft = Math.max(VIEWPORT_MARGIN, vw - menuWidth - VIEWPORT_MARGIN);
        const left = Math.round(Math.min(Math.max(VIEWPORT_MARGIN, this.props.left), maxLeft));
        return { left, top, maxHeight };
    }

    _reposition() {
        const el = this.menuRef();
        if (!el) {
            return;
        }
        const width = el.offsetWidth || DEFAULT_MENU_WIDTH;
        const height = Math.max(el.scrollHeight, el.offsetHeight) || DEFAULT_MENU_HEIGHT;
        const next = this._computeCoords(width, height);
        if (
            next.left !== this.layout.left ||
            next.top !== this.layout.top ||
            next.maxHeight !== this.layout.maxHeight
        ) {
            this.layout.left = next.left;
            this.layout.top = next.top;
            this.layout.maxHeight = next.maxHeight;
        }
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
        return `left: ${this.layout.left}px; top: ${this.layout.top}px; max-height: ${this.layout.maxHeight}px;`;
    }
}
