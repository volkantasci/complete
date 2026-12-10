// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

const cmdCategory = registry.category("discuss.channel_commands");

const canUseTicketCommands = ({ store, channel }) =>
    Boolean(
        store.has_access_livechat &&
            store.helpdesk_livechat_active &&
            channel?.channel_type === "livechat"
    );

cmdCategory.add("ticket", {
    condition: canUseTicketCommands,
    help: _t("Create a helpdesk ticket (/ticket subject)"),
    methodName: "execute_command_helpdesk",
});

cmdCategory.add("search_tickets", {
    condition: canUseTicketCommands,
    help: _t("Search helpdesk tickets (/search_tickets keywords)"),
    methodName: "execute_command_helpdesk_search",
});
