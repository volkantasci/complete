// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

const SLASH_COMMANDS = [
    [
        "ticket",
        "execute_command_helpdesk",
        _t("Log a new support request (/ticket subject)"),
    ],
    [
        "search_tickets",
        "execute_command_helpdesk_search",
        _t("Look up existing support tickets (/search_tickets query)"),
    ],
];

function isLivechatDeskReady(ctx) {
    const isLive = ctx.channel?.channel_type === "livechat";
    const enabled = Boolean(ctx.store?.helpdesk_livechat_active);
    const allowed = Boolean(ctx.store?.has_access_livechat);
    return isLive && enabled && allowed;
}

const commandRegistry = registry.category("discuss.channel_commands");
for (const [trigger, handler, description] of SLASH_COMMANDS) {
    commandRegistry.add(trigger, {
        condition: isLivechatDeskReady,
        help: description,
        methodName: handler,
    });
}
