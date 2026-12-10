// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

const TICKET_ACTION_SPEC = {
    formFields: [
        { type: "char", name: "partner_name", string: _t("Full Name"), fillWith: "name", required: true },
        { type: "tel", name: "partner_phone", string: _t("Phone Number"), fillWith: "phone" },
        { type: "email", name: "partner_email", string: _t("Email Address"), fillWith: "email", required: true },
        { type: "char", name: "partner_company_name", string: _t("Company Name"), fillWith: "commercial_company_name" },
        { type: "char", name: "name", string: _t("Message Subject"), modelRequired: true },
        { type: "text", name: "description", string: _t("Ask Your Question"), required: true },
    ],
    fields: [
        {
            name: "team_id",
            type: "many2one",
            relation: "helpdesk.team",
            domain: [["use_website_helpdesk_form", "=", true]],
            string: _t("Helpdesk Team"),
            title: _t("Assign tickets submitted here to the selected team."),
        },
    ],
    successPage: "/your-ticket-has-been-submitted",
};

for (const categoryName of ["website.form_editor_actions", "builder.form_editor_actions"]) {
    const cat = registry.category(categoryName);
    if (!cat.contains("create_ticket")) {
        cat.add("create_ticket", TICKET_ACTION_SPEC);
    }
}
