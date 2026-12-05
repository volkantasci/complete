/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { t } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { PhoneField, phoneField, phoneFieldProps } from "@web/views/fields/phone/phone_field";

Object.assign(phoneFieldProps, {
    enableWhatsapp: t.boolean().optional(true),
});

patch(PhoneField.prototype, {
    setup() {
        super.setup();
        this.waAction = useService("action");
    },
    get actionButtons() {
        const base = super.actionButtons;
        if (!this.props.enableWhatsapp || !this.value) {
            return base;
        }
        return [
            ...base,
            {
                icon: "oi_whatsapp",
                name: _t("WhatsApp"),
                onSelected: async () => {
                    const rec = this.props.record;
                    await rec.save();
                    const ctx = {
                        ...user.context,
                        active_model: rec.resModel,
                        active_id: rec.resId,
                        active_ids: rec.resId ? [rec.resId] : [],
                        default_phone: this.value,
                    };
                    this.waAction.doAction(
                        {
                            type: "ir.actions.act_window",
                            target: "new",
                            name: _t("Send WhatsApp Message"),
                            res_model: "whatsapp.composer",
                            views: [[false, "form"]],
                            context: ctx,
                        },
                        { onClose: () => rec.load() }
                    );
                },
            },
        ];
    },
});

patch(phoneField, {
    extractProps({ options }) {
        const props = super.extractProps(...arguments);
        props.enableWhatsapp = options.enable_whatsapp !== undefined ? options.enable_whatsapp : true;
        return props;
    },
    supportedOptions: [
        ...(phoneField.supportedOptions || []),
        {
            label: _t("Enable WhatsApp"),
            name: "enable_whatsapp",
            type: "boolean",
            default: true,
        },
    ],
});
