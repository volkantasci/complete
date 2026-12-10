// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { LivechatCommandDialog } from "@im_livechat/core/common/livechat_command_dialog";
import { registerThreadAction } from "@mail/core/common/thread_actions";
import { _t } from "@web/core/l10n/translation";
import { usePopover } from "@web/core/popover/popover_hook";

const TICKET_ACTION_ID = "create-ticket";

function shouldOfferTicketButton(envCtx) {
    const liveChannel = envCtx.channel?.channel_type === "livechat";
    const outsideSidebar = !envCtx.owner.isDiscussSidebarChannelActions;
    const deskAvailable =
        Boolean(envCtx.store.helpdesk_livechat_active) &&
        Boolean(envCtx.store.has_access_create_ticket);
    return liveChannel && outsideSidebar && deskAvailable;
}

registerThreadAction(TICKET_ACTION_ID, {
    condition: shouldOfferTicketButton,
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
    onSelected(payload, ev) {
        if (this.ticketPopover.isOpen) {
            this.ticketPopover.close();
            return;
        }
        const selector = `[name="${payload.action.id}"]`;
        const triggerEl =
            ev?.currentTarget ||
            payload.rootRef?.()?.querySelector?.(selector) ||
            document.querySelector(selector);
        if (triggerEl) {
            this.ticketPopover.open(triggerEl, {
                thread: payload.thread,
                close: () => this.ticketPopover.close(),
                commandName: "ticket",
                icon: "support",
                placeholderText: _t("e.g. Damaged shipment reported"),
                title: _t("Create Ticket"),
            });
        }
    },
});
