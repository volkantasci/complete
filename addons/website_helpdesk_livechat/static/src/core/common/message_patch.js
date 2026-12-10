// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Message } from "@mail/core/common/message_model";
import { rpc } from "@web/core/network/rpc";
import { patch } from "@web/core/utils/patch";

const CREATE_TICKET_NOTIF = "create-ticket";

patch(Message.prototype, {
    get notificationHidden() {
        const isInternal = this.store.self_user?.share === false;
        if (!isInternal && this.notificationType === CREATE_TICKET_NOTIF) {
            return true;
        }
        return super.notificationHidden;
    },
});

if (typeof document !== "undefined") {
    document.addEventListener("click", async (ev) => {
        const moreLink = ev.target.closest("a.o_load_more[data-keyword]");
        if (!moreLink) {
            return;
        }
        ev.preventDefault();
        const keyword = moreLink.dataset.keyword || "";
        const offset = Number(moreLink.dataset.offset || 0);
        moreLink.textContent = "Loading...";
        try {
            const batch = await rpc("/web/dataset/call_kw/discuss.channel/fetch_ticket_by_keyword", {
                model: "discuss.channel",
                method: "fetch_ticket_by_keyword",
                args: [keyword, offset, 5],
                kwargs: {},
            });
            const container = moreLink.closest("div")?.previousElementSibling;
            if (container && container.classList.contains("o_wh_ticket_search_list")) {
                for (const tk of batch.tickets || []) {
                    const li = document.createElement("li");
                    const a = document.createElement("a");
                    a.href = tk.url;
                    a.dataset.oeModel = "helpdesk.ticket";
                    a.dataset.oeId = String(tk.id);
                    a.textContent = `${tk.name} (#${tk.ticket_ref})`;
                    li.appendChild(a);
                    container.appendChild(li);
                }
            }
            if (batch.has_more) {
                moreLink.dataset.offset = String(batch.next_offset);
                moreLink.textContent = "Load More";
            } else {
                moreLink.closest("div")?.remove();
            }
        } catch {
            moreLink.textContent = "Load More";
        }
    });
}
