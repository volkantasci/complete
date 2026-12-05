// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, signal, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

export class AppointmentTemplatePickerDialog extends Component {
    static template = "appointment.AppointmentTemplatePickerDialog";
    static components = { Dialog };

    props = useProps({
        close: t.function(),
        onSelectTemplate: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.templates = signal([]);
        this.loading = signal(false);
        this.title = _t("Create an Appointment");
        onWillStart(async () => {
            const items = await this.orm.call(
                "appointment.type",
                "get_appointment_type_templates_data",
                []
            );
            this.templates.set(items || []);
        });
    }

    async onPick(templateKey) {
        if (this.loading()) {
            return;
        }
        this.loading.set(true);
        try {
            await this.props.onSelectTemplate(templateKey);
            this.props.close();
        } finally {
            this.loading.set(false);
        }
    }

    async onCreateFromScratch() {
        await this.onPick("scratch");
    }
}
