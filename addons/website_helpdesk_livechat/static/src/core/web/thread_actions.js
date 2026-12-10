// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { LivechatCommandDialog } from "@im_livechat/core/common/livechat_command_dialog";
import { registerThreadAction } from "@mail/core/common/thread_actions";
import { _t } from "@web/core/l10n/translation";
import { usePopover } from "@web/core/popover/popover_hook";

registerThreadAction("create-ticket", {
    condition: ({ channel, owner, store }) =>
        Boolean(
            channel?.channel_type === "livechat" &&
                store.has_access_create_ticket &&
                store.helpdesk_livechat_active &&
                !owner.isDiscussSidebarChannelActions
        ),
    icon: "support",
    name: _t("Create Ticket"),
    sequence: 20,
    sequenceGroup: 20,
    setup() {
        this.ticketPopover = usePopover(LivechatCommandDialog, {
            popoverClass: "o-livechat-ticket-popover p-0 border shadow-sm",
            position: "bottom-end",
        });
    },
    onSelected({ action, rootRef, thread }, ev) {
        if (this.ticketPopover.isOpen) {
            this.ticketPopover.close();
            return;
        }
        const anchor =
            ev?.currentTarget ||
            rootRef?.()?.querySelector?.(`[name="${action.id}"]`) ||
            document.querySelector(`[name="${action.id}"]`);
        if (anchor) {
            this.ticketPopover.open(anchor, {
                thread,
                close: () => this.ticketPopover.close(),
                commandName: "ticket",
                icon: "support",
                placeholderText: _t("e.g. Damaged shipment reported"),
                title: _t("Create Ticket"),
            });
        }
    },
});
