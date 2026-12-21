// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import {
    MODULE_STATUS,
    NewContentSystrayItem,
} from "@website/client_actions/website_preview/new_content_systray_item";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

patch(NewContentSystrayItem.prototype, {
    setup() {
        super.setup(...arguments);
        const appointmentTitle = _t("Appointment Form");
        const appointmentDescription = _t("Book customer meetings from your website");
        const appointmentXmlId = "base.module_appointment";
        const appointmentEntry = {
            moduleName: "appointment",
            moduleXmlId: appointmentXmlId,
            status: MODULE_STATUS.NOT_INSTALLED,
            icon: "/website_enterprise/static/src/img/appointment.svg",
            title: appointmentTitle,
            description: appointmentDescription,
        };
        this.state.newContentElements.push(appointmentEntry);
    },
});
