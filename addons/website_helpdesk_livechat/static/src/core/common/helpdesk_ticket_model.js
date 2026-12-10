// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Record } from "@mail/model/export";

export class HelpdeskTicket extends Record {
    static _name = "helpdesk.ticket";
    static id = "id";

    /** @type {number} */
    id;
    /** @type {string} */
    name;
}

HelpdeskTicket.register();
