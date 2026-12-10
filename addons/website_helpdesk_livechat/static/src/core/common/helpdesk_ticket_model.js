// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Record as MailRecord } from "@mail/model/export";

const TICKET_RECORD_MODEL = "helpdesk.ticket";

export class SupportTicketItem extends MailRecord {
    static id = "id";
    static _name = TICKET_RECORD_MODEL;

    id = undefined;
    name = "";
}

SupportTicketItem.register();
